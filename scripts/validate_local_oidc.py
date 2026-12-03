"""Offline OIDC regression: archive source, never copy existing keys or .env files."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile

ROOT = Path(__file__).resolve().parents[1]
TEMP = Path("C:/Users/Public/nas_home/AI/GameEditor/linshi")
FOCUSED = [
    "easyemail-oidc.test.ts", "oauth.test.ts", "other.test.ts",
    "hosted-login.test.ts", "naccount-optimizations.test.ts",
    "identity-main/logout.test.ts", "request-latency.test.ts",
]
OVERLAY = [
    "src/handlers/other.ts",
    "src/__tests__/normal/other.test.ts",
    "src/__tests__/normal/easyemail-oidc.test.ts",
]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--label", required=True, choices=["baseline", "candidate"])
    args = parser.parse_args()
    TEMP.mkdir(parents=True, exist_ok=True)
    receipt_dir = Path(tempfile.mkdtemp(prefix=f"na340-{args.label}-", dir=TEMP))
    env = {k: v for k, v in os.environ.items() if k.upper() in {
        "PATH", "SYSTEMROOT", "WINDIR", "COMSPEC", "PATHEXT", "SYSTEMDRIVE",
        "PROCESSOR_ARCHITECTURE", "NUMBER_OF_PROCESSORS",
    }}
    env.update(TEMP=str(receipt_dir), TMP=str(receipt_dir), CI="1",
               NACCOUNT_TEMP=str(receipt_dir), PYTHONIOENCODING="utf-8",
               PYTHONDONTWRITEBYTECODE="1")
    commands = []

    def run(name, command, cwd):
        started = time.monotonic()
        with (receipt_dir / f"{name}.log").open("wb") as log:
            result = subprocess.run(command, cwd=cwd, env=env, stdout=log,
                                    stderr=subprocess.STDOUT, check=False)
        commands.append({"name": name, "command": command, "cwd": str(cwd),
                         "exitCode": result.returncode,
                         "durationSeconds": round(time.monotonic() - started, 3)})
        return result.returncode

    source = ROOT / "melody-auth"
    archive = receipt_dir / "source.zip"
    if run("archive", ["git", "archive", "--format=zip", f"--output={archive}",
                       "HEAD", "server"], source):
        raise RuntimeError("Source archive failed")
    with zipfile.ZipFile(archive) as bundle:
        # Only tracked application/test files; private keys and runtime data are excluded.
        names = bundle.namelist()
        if any(Path(n).suffix == ".pem" or Path(n).name.startswith(".env") for n in names):
            raise RuntimeError("Unexpected credential file in tracked source archive")
        bundle.extractall(receipt_dir / "source")
    server = receipt_dir / "source/server"
    inputs = {}
    for relative in OVERLAY:
        if args.label == "baseline" and not relative.endswith("/easyemail-oidc.test.ts"):
            continue
        original = source / "server" / relative
        if original.exists():
            target = server / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(original, target)
            inputs[relative] = hashlib.sha256(target.read_bytes()).hexdigest()
    modules = (source / "server/node_modules").resolve(strict=True)
    if modules.drive.upper() != "C:":
        raise RuntimeError("Dependencies must be on local C:")
    # A directory junction reuses installed dependencies; no install or download occurs.
    junction = server / "node_modules"
    ps = ["powershell.exe", "-NoProfile", "-Command",
          f"New-Item -ItemType Junction -Path '{junction}' -Target '{modules}' | Out-Null"]
    if run("dependencies", ps, ROOT):
        raise RuntimeError("Could not link local dependencies")
    node = shutil.which("node", path=env["PATH"])
    if not node:
        raise RuntimeError("Node is not installed")
    # These are disposable test-only keys, generated locally and never printed.
    key_script = (
        "const {generateKeyPairSync}=require('node:crypto');"
        "const fs=require('node:fs');"
        "const k=generateKeyPairSync('rsa',{modulusLength:2048,"
        "publicKeyEncoding:{type:'spki',format:'pem'},"
        "privateKeyEncoding:{type:'pkcs8',format:'pem'}});"
        "fs.writeFileSync('node_jwt_public_key.pem',k.publicKey);"
        "fs.writeFileSync('node_jwt_private_key.pem',k.privateKey);"
    )
    if run("synthetic-keys", [node, "-e", key_script], server):
        raise RuntimeError("Test key generation failed")
    guard = ROOT / "scripts/local_oidc_guard.cjs"
    env["NODE_OPTIONS"] = f'--require="{guard.as_posix()}"'
    # Verify the guard without opening a socket.
    guard_exit = run("network-guard", [node, "-e",
        "try{require('node:net').connect(443,'example.test');process.exit(1)}"
        "catch(e){if(e.message!=='NACCOUNT_LOCAL_NETWORK_DISABLED')process.exit(2)}"], server)
    if guard_exit == 0:
        tests = [f"src/__tests__/normal/{name}" for name in FOCUSED]
        run("focused", [node, str(modules / "vitest/vitest.mjs"), "run", *tests,
                        "--maxWorkers=2", "--minWorkers=1", "--reporter=json",
                        f"--outputFile={receipt_dir / 'focused.json'}"], server)
        run("typecheck", [node, str(modules / "typescript/bin/tsc"), "--noEmit"], server)
    result = {
        "scope": "local synthetic fixtures only; not production or EasyEmail browser acceptance",
        "label": args.label, "commands": commands, "overlaySha256": inputs,
        "network": "Node socket/TLS/UDP blocked; fetch mocked by existing test setup",
        "secrets": "No existing keys or environment credentials copied; fresh test-only RSA",
    }
    report = receipt_dir / "focused.json"
    if report.exists():
        data = json.loads(report.read_text(encoding="utf-8"))
        result["tests"] = {key: data.get(key) for key in [
            "numTotalTests", "numPassedTests", "numFailedTests", "numPendingTests",
        ]}
    (receipt_dir / "receipt.json").write_text(
        json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"receipt": str(receipt_dir / "receipt.json"),
                      "tests": result.get("tests"),
                      "exitCodes": {item["name"]: item["exitCode"] for item in commands}}))
    return int(any(item["exitCode"] != 0 for item in commands))


if __name__ == "__main__":
    sys.exit(main())

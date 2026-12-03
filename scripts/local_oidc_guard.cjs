// This preload is only used by the isolated local regression runner.
const net = require('node:net')
const tls = require('node:tls')
const dgram = require('node:dgram')
const deny = () => { throw new Error('NACCOUNT_LOCAL_NETWORK_DISABLED') }
net.Socket.prototype.connect = deny
tls.connect = deny
dgram.createSocket = deny
globalThis.fetch = deny

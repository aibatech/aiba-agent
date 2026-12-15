"""Private DNS and trusted TLS for the dashboard pairing workflow on loopback."""
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import json
import os
import socket
from threading import Thread
from unittest.mock import patch

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID
from computer.companion import NodeCompanion,main,make_server
from computer.private_pairing import OneTimeInvitation,encode
from security.private_file import read_private_text


@contextmanager
def private_device(root):
    host='browser-node.fixture.ts.net'
    key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
    name=x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,host)])
    now=datetime.now(timezone.utc)
    cert=(x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
          .serial_number(x509.random_serial_number()).not_valid_before(now-timedelta(minutes=1))
          .not_valid_after(now+timedelta(hours=1)).add_extension(x509.SubjectAlternativeName([x509.DNSName(host)]),False)
          .add_extension(x509.BasicConstraints(ca=True,path_length=None),True).sign(key,hashes.SHA256()))
    cert_path=root/'fixture.pem';key_path=root/'fixture.key'
    cert_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    key_path.write_bytes(key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,
                                           serialization.NoEncryption()))
    directory=root/'managed'
    main(['--data',str(directory),'init','--owner','default','--workspace',str(root/'managed-work'),
          '--allow','status','--allow','revoke'])
    main(['--data',str(directory),'enable'])
    node=NodeCompanion(directory)
    node.invitation=OneTimeInvitation(host,json.loads(read_private_text(node.config_path)))
    with make_server(node,port=0,cert=cert_path,key=key_path) as server:
        thread=Thread(target=server.serve_forever);thread.start()
        original=socket.getaddrinfo
        def resolve(name,port,*args,**kwargs):
            if name==host:name,port='127.0.0.1',server.server_port
            return original(name,port,*args,**kwargs)
        try:
            with patch.object(socket,'getaddrinfo',resolve),patch.dict(os.environ,{
                'SSL_CERT_FILE':str(cert_path),'AIBA_MASTER_KEY':'disposable-dashboard-pairing-fixture'}):
                yield encode(node.invitation.fields)
        finally:server.shutdown();thread.join(3)

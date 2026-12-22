HOST = "msnmsgr.escargot.chat"
NS_PORT = 1863
NOTIFICATION_SERVER = (HOST, NS_PORT)


def url(path, scheme="https"):
    return "%s://%s%s" % (scheme, HOST, path)

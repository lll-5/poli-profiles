import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PROFILES_DIR = os.environ.get('PROFILES_DIR', os.path.join(BASE_DIR, 'data', 'profiles'))
README_PATH = os.path.join(PROFILES_DIR, 'README.md')

HOST = os.environ.get('HOST', '127.0.0.1')
PORT = int(os.environ.get('PORT', '8000'))
DEBUG = os.environ.get('DEBUG', '0') == '1'

CACHE_TTL = 60

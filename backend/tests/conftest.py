import os, sys, tempfile
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
# use temp sqlite for tests
os.environ["ILLUMINATI_DB"] = os.path.join(tempfile.gettempdir(), "illuminati_test.db")

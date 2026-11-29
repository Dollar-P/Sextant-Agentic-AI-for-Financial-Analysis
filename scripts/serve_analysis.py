"""Start the production frontend and managed execution on IPv4 loopback only."""
from argparse import ArgumentParser
from pathlib import Path
import sys

import uvicorn

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def main():
    args = ArgumentParser(description=__doc__)
    args.add_argument("--port", type=int, default=8000)
    port = args.parse_args().port
    if not (ROOT / "web" / "dist" / "index.html").is_file():
        args.error("Build the frontend in web/ first.")
    from api.analysis import Analysis
    from api.main import ReadOnlyGets, create_app

    app = ReadOnlyGets(create_app(Analysis(local_launcher=True)))
    uvicorn.run(app, host="127.0.0.1", port=port, workers=1, proxy_headers=False)


if __name__ == "__main__":
    main()

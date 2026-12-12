import argparse
import logging

from .tracking import CameraWorker
from .web import create_app


def main():
    parser = argparse.ArgumentParser(description="V4L2 camera target tracker, without motor control")
    parser.add_argument("--device", default="auto", help="USB by-id capture path or /dev/videoN")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--width", type=int, default=640)
    parser.add_argument("--height", type=int, default=480)
    parser.add_argument("--fps", type=int, default=15)
    args = parser.parse_args()
    if not (160 <= args.width <= 1920 and 120 <= args.height <= 1080 and 1 <= args.fps <= 60):
        parser.error("Unsupported capture dimensions/fps")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    logging.getLogger("werkzeug").setLevel(logging.WARNING)
    camera = CameraWorker(args.device, args.width, args.height, args.fps)
    camera.start()
    try:
        create_app(camera).run(host=args.host, port=args.port, threaded=True, use_reloader=False, debug=False)
    finally:
        camera.stop()


if __name__ == "__main__":
    main()

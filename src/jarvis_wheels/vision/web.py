"""Small headless camera monitor; this module has no robot-control dependency."""

from pathlib import Path

from flask import Flask, Response, jsonify, request


def create_app(camera):
    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = 4096

    @app.after_request
    def no_cache(response):
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/")
    def index():
        return Response(Path(__file__).with_name("index.html").read_text(encoding="utf-8"), mimetype="text/html")

    @app.get("/api/status")
    def status():
        info, _ = camera.snapshot()
        return jsonify(info)

    @app.get("/frame.jpg")
    def frame():
        info, jpeg = camera.snapshot()
        if jpeg is None:
            return jsonify(info), 503
        return Response(jpeg, mimetype="image/jpeg", headers={"X-Frame-ID": str(info["frame_id"])})

    @app.post("/api/target")
    def select_target():
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            return jsonify(error="Expected a JSON object"), 400
        try:
            camera.select(payload.get("bbox"))
        except ValueError as exc:
            return jsonify(error=str(exc)), 400
        except RuntimeError as exc:
            return jsonify(error=str(exc)), 409
        return jsonify(accepted=True), 202

    @app.post("/api/reset")
    def reset():
        camera.reset()
        return jsonify(accepted=True), 202

    @app.post("/api/focus")
    def focus_region():
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            return jsonify(error="Expected a JSON object"), 400
        try:
            camera.set_focus(payload.get("bbox"))
        except ValueError as exc:
            return jsonify(error=str(exc)), 400
        return jsonify(accepted=True), 202

    @app.post("/api/focus/reset")
    def reset_focus_reference():
        camera.reset_focus_reference()
        return jsonify(accepted=True), 202

    return app

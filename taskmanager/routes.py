"""REST JSON API uç noktaları (Flask Blueprint).

* /api/auth/* dışındaki tüm uç noktalar giriş yapmış kullanıcı gerektirir (401).
* Durum değiştiren tüm isteklerde `X-Requested-With: fetch` başlığı zorunludur (CSRF koruması).
* Bu sürümde proje ve kişi silme uç noktası YOKTUR (DELETE /api/projects/<id> ve
  DELETE /api/people/<id> 405 döner). Görev silme kullanılabilir.
"""

import io

from flask import Blueprint, current_app, g, jsonify, request, send_file

from . import auth, demo_data, notifications, repository, services
from .services import ServiceError

api = Blueprint("api", __name__, url_prefix="/api")

PUBLIC_ENDPOINTS = {"api.auth_config", "api.login", "api.register", "api.me"}
UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


@api.before_request
def _guard():
    if request.method in UNSAFE_METHODS and request.headers.get(auth.CSRF_HEADER) != auth.CSRF_VALUE:
        return jsonify(error="Geçersiz istek kaynağı."), 403
    g.user = auth.current_user()
    if request.endpoint not in PUBLIC_ENDPOINTS and g.user is None:
        return jsonify(error="Oturumunuz sona erdi. Lütfen tekrar giriş yapın."), 401
    return None


def _body():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ServiceError("İstek gövdesi geçerli bir JSON nesnesi olmalıdır.")
    return data


@api.errorhandler(ServiceError)
def _handle_service_error(err):
    payload = {"error": err.message}
    if err.field:
        payload["field"] = err.field
    return jsonify(payload), err.status


# -------------------------------------------------------------------- auth
@api.get("/auth/config")
def auth_config():
    return jsonify({
        "allow_registration": current_app.config.get("ALLOW_REGISTRATION", True),
        "demo": demo_data.login_hint(),
    })


@api.post("/auth/login")
def login():
    body = _body()
    user = auth.authenticate(body.get("email"), body.get("password"), request.remote_addr or "?")
    return jsonify(user)


@api.post("/auth/register")
def register():
    user = services.register(_body())
    auth.login_user(user["id"], repository.get_auth_state(user["id"])["session_version"])
    return jsonify(user), 201


@api.post("/auth/logout")
def logout():
    auth.logout_user()
    return jsonify(ok=True)


@api.get("/auth/me")
def me():
    if g.user is None:
        return jsonify(error="Giriş yapılmamış."), 401
    return jsonify(g.user)


# -------------------------------------------------------------- my account
@api.put("/me")
def update_me():
    return jsonify(services.update_me(g.user, _body()))


@api.put("/me/password")
def change_password():
    version = services.change_password(g.user, _body())
    auth.refresh_session_version(version)  # bu oturum açık kalır, diğerleri kapanır
    return jsonify(ok=True)


@api.post("/me/avatar")
def upload_avatar():
    return jsonify(services.save_avatar(g.user, request.files.get("avatar")))


@api.delete("/me/avatar")
def delete_avatar():
    return jsonify(services.remove_avatar(g.user))


# ---------------------------------------------------------------- projects
@api.get("/projects")
def list_projects():
    return jsonify(services.list_projects(g.user))


@api.post("/projects")
def create_project():
    return jsonify(services.create_project(_body(), g.user)), 201


@api.get("/projects/<int:project_id>")
def get_project(project_id):
    return jsonify(services.get_project(project_id, g.user))


@api.put("/projects/<int:project_id>")
def update_project(project_id):
    return jsonify(services.update_project(project_id, _body(), g.user))


# ------------------------------------------------------------------ people
@api.get("/people")
def list_people():
    return jsonify(services.list_people(g.user))


@api.post("/people")
def create_person():
    return jsonify(services.create_person(_body(), g.user)), 201


@api.put("/people/<int:person_id>")
def update_person(person_id):
    return jsonify(services.update_person(person_id, _body(), g.user))


@api.get("/people/<int:person_id>/avatar")
def person_avatar(person_id):
    data, mimetype = services.avatar_file(person_id)
    response = send_file(io.BytesIO(data), mimetype=mimetype, max_age=60 * 60 * 24 * 30)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Cache-Control"] = "private, max-age=2592000"  # URL ?v=<sürüm> ile değişir
    return response


# ----------------------------------------------------------------- members
@api.get("/projects/<int:project_id>/members")
def list_members(project_id):
    return jsonify(services.list_members(project_id, g.user))


@api.post("/projects/<int:project_id>/members")
def add_member(project_id):
    return jsonify(services.add_member(project_id, _body(), g.user)), 201


@api.put("/projects/<int:project_id>/members/<int:person_id>")
def update_member(project_id, person_id):
    return jsonify(services.update_member_role(project_id, person_id, _body(), g.user))


@api.delete("/projects/<int:project_id>/members/<int:person_id>")
def remove_member(project_id, person_id):
    return jsonify(services.remove_member(project_id, person_id, g.user))


# ------------------------------------------------------------------- tasks
@api.get("/projects/<int:project_id>/tasks")
def project_tasks(project_id):
    return jsonify(services.project_board(project_id, g.user))


@api.post("/projects/<int:project_id>/tasks")
def create_task(project_id):
    return jsonify(services.create_task(project_id, _body(), g.user)), 201


@api.put("/tasks/<int:task_id>")
def update_task(task_id):
    return jsonify(services.update_task(task_id, _body(), g.user))


@api.delete("/tasks/<int:task_id>")
def delete_task(task_id):
    return jsonify(services.delete_task(task_id, g.user))


@api.put("/tasks/<int:task_id>/status")
def update_task_status(task_id):
    return jsonify(services.update_task_status(task_id, _body(), g.user))


@api.put("/tasks/<int:task_id>/assignee")
def update_task_assignee(task_id):
    return jsonify(services.update_task_assignee(task_id, _body(), g.user))


# ----------------------------------------------------------- notifications
@api.get("/notifications")
def list_notifications():
    return jsonify({
        "mailer": notifications.get_mailer().name,
        "interval_seconds": current_app.config["REMINDER_INTERVAL_SECONDS"],
        "scheduler_running": "reminder_scheduler" in current_app.extensions,
        "items": repository.list_notifications_for_user(g.user["id"]),
    })


@api.post("/notifications/run")
def run_notifications():
    return jsonify(notifications.send_due_reminders())

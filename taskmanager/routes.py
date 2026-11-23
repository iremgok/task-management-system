"""REST JSON API uç noktaları (Flask Blueprint).

* /api/auth/* dışındaki tüm uç noktalar giriş yapmış kullanıcı gerektirir (401).
* Durum değiştiren tüm isteklerde `X-Requested-With: fetch` başlığı zorunludur (CSRF koruması).
* Projeler ve kişiler kalıcı olarak silinemez (DELETE /api/projects/<id> ve DELETE /api/people/<id>
  405 döner). Bunun yerine pasif silme vardır: POST /api/projects/<id>/archive,
  POST /api/people/<id>/deactivate, POST /api/me/delete.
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


@api.put("/me/preferences")
def update_preferences():
    """Dil (tr/en) ve tema (light/dark)."""
    return jsonify(services.set_preferences(g.user, _body()))


@api.post("/me/delete")
def delete_me():
    """Hesabı Sil: pasif silme (şifre + onay metni). Oturum kapatılır."""
    services.delete_me(g.user, _body())
    auth.logout_user()
    return jsonify(ok=True)


def _flag(name):
    return request.args.get(name, "").lower() in {"1", "true", "yes"}


def _int_arg(name):
    value = request.args.get(name, "")
    return int(value) if value.isdigit() else None


# ---------------------------------------------------------------- projects
@api.get("/projects")
def list_projects():
    return jsonify(services.list_projects(g.user, archived=_flag("archived")))


@api.post("/projects/<int:project_id>/archive")
def archive_project(project_id):
    return jsonify(services.archive_project(project_id, g.user))


@api.post("/projects/<int:project_id>/restore")
def restore_project(project_id):
    return jsonify(services.restore_project(project_id, g.user))


@api.post("/projects/<int:project_id>/columns")
def create_column(project_id):
    return jsonify(services.create_column(project_id, _body(), g.user)), 201


@api.put("/columns/<int:column_id>")
def update_column(column_id):
    return jsonify(services.update_column(column_id, _body(), g.user))


@api.delete("/columns/<int:column_id>")
def delete_column(column_id):
    return jsonify(services.delete_column(column_id, g.user, {"target_column_id": request.args.get("target")}))


@api.put("/columns/<int:column_id>/collapsed")
def set_column_collapsed(column_id):
    return jsonify(services.set_column_collapsed(column_id, _body(), g.user))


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
    return jsonify(services.list_people(g.user, include_inactive=_flag("include_inactive")))


@api.post("/people/<int:person_id>/deactivate")
def deactivate_person(person_id):
    return jsonify(services.deactivate_person(person_id, g.user))


@api.post("/people/deactivate")
def deactivate_people():
    """Toplu pasif silme (yönetici)."""
    return jsonify(services.deactivate_people(_body(), g.user))


@api.post("/people/<int:person_id>/activate")
def activate_person(person_id):
    return jsonify(services.activate_person(person_id, g.user))


@api.get("/performance")
def performance():
    return jsonify(services.performance(g.user))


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


@api.put("/tasks/<int:task_id>/column")
def move_task(task_id):
    return jsonify(services.move_task_to_column(task_id, _body(), g.user))


# ---------------------------------------------------------------- subtasks
@api.get("/tasks/<int:task_id>/subtasks")
def list_subtasks(task_id):
    return jsonify(services.list_subtasks(task_id, g.user))


@api.post("/tasks/<int:task_id>/subtasks")
def create_subtask(task_id):
    return jsonify(services.create_subtask(task_id, _body(), g.user)), 201


@api.put("/subtasks/<int:subtask_id>")
def update_subtask(subtask_id):
    return jsonify(services.update_subtask(subtask_id, _body(), g.user))


@api.delete("/subtasks/<int:subtask_id>")
def delete_subtask(subtask_id):
    return jsonify(services.delete_subtask(subtask_id, g.user))


# ------------------------------------------------------------------- notes
@api.get("/notes")
def list_notes():
    return jsonify(services.list_notes(g.user))


@api.post("/notes")
def create_note():
    return jsonify(services.create_note(_body(), g.user)), 201


@api.put("/notes/<int:note_id>")
def update_note(note_id):
    return jsonify(services.update_note(note_id, _body(), g.user))


@api.put("/notes/<int:note_id>/move")
def move_note(note_id):
    return jsonify(services.move_note(note_id, _body(), g.user))


@api.delete("/notes/<int:note_id>")
def delete_note(note_id):
    return jsonify(services.delete_note(note_id, g.user))


# -------------------------------------------------------------- note pages
@api.get("/note-pages")
def list_note_pages():
    return jsonify(services.list_note_pages(g.user))


@api.post("/note-pages")
def create_note_page():
    return jsonify(services.create_note_page(_body(), g.user)), 201


@api.get("/note-pages/default")
def default_note_page():
    return jsonify(services.default_note_page(g.user))


@api.get("/note-pages/<int:page_id>")
def get_note_page(page_id):
    return jsonify(services.get_note_page(page_id, g.user))


@api.put("/note-pages/<int:page_id>")
def update_note_page(page_id):
    return jsonify(services.update_note_page(page_id, _body(), g.user))


@api.delete("/note-pages/<int:page_id>")
def delete_note_page(page_id):
    return jsonify(services.delete_note_page(page_id, g.user))


# ------------------------------------------------------------------ events
@api.get("/events")
def list_events():
    return jsonify(services.list_events(g.user, request.args.get("start"), request.args.get("end")))


@api.post("/events")
def create_event():
    return jsonify(services.create_event(_body(), g.user)), 201


@api.put("/events/<int:event_id>")
def update_event(event_id):
    return jsonify(services.update_event(event_id, _body(), g.user))


@api.delete("/events/<int:event_id>")
def delete_event(event_id):
    return jsonify(services.delete_event(event_id, g.user))


@api.put("/events/<int:event_id>/response")
def respond_event(event_id):
    return jsonify(services.respond_event(event_id, _body(), g.user))


# ---------------------------------------------------------------- messages
@api.get("/conversations")
def list_conversations():
    return jsonify(services.list_conversations(g.user))


@api.post("/conversations/direct")
def open_direct_conversation():
    return jsonify(services.open_direct_conversation(_body(), g.user))


@api.get("/conversations/<int:conversation_id>/messages")
def list_messages(conversation_id):
    return jsonify(services.list_messages(conversation_id, g.user,
                                          after_id=_int_arg("after") or 0, before_id=_int_arg("before")))


@api.post("/conversations/<int:conversation_id>/messages")
def send_message(conversation_id):
    return jsonify(services.send_message(conversation_id, _body(), g.user)), 201


# ----------------------------------------------------------- notifications
@api.get("/notifications")
def list_notifications():
    return jsonify({
        "mailer": notifications.get_mailer().name,
        "interval_seconds": current_app.config["REMINDER_INTERVAL_SECONDS"],
        "scheduler_running": "reminder_scheduler" in current_app.extensions,
        "items": repository.list_notifications_for_user(g.user["id"]),
        # Kullanıcıya gönderilen diğer e-postalar (projeye eklenme/çıkarılma, toplantı daveti)
        "mails": repository.list_mail_log(g.user["email"], limit=50),
    })


@api.post("/notifications/run")
def run_notifications():
    return jsonify(notifications.send_due_reminders())

"""REST JSON API uç noktaları (Flask Blueprint)."""

from flask import Blueprint, current_app, jsonify, request

from . import notifications, repository, services
from .services import ServiceError

api = Blueprint("api", __name__, url_prefix="/api")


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


# ---------------------------------------------------------------- projects
@api.get("/projects")
def list_projects():
    return jsonify(services.list_projects())


@api.post("/projects")
def create_project():
    return jsonify(services.create_project(_body())), 201


@api.get("/projects/<int:project_id>")
def get_project(project_id):
    return jsonify(services.get_project(project_id))


@api.put("/projects/<int:project_id>")
def update_project(project_id):
    return jsonify(services.update_project(project_id, _body()))


@api.delete("/projects/<int:project_id>")
def delete_project(project_id):
    return jsonify(services.delete_project(project_id))


# ------------------------------------------------------------------ people
@api.get("/people")
def list_people():
    return jsonify(services.list_people())


@api.post("/people")
def create_person():
    return jsonify(services.create_person(_body())), 201


@api.put("/people/<int:person_id>")
def update_person(person_id):
    return jsonify(services.update_person(person_id, _body()))


@api.delete("/people/<int:person_id>")
def delete_person(person_id):
    return jsonify(services.delete_person(person_id))


# ----------------------------------------------------------------- members
@api.get("/projects/<int:project_id>/members")
def list_members(project_id):
    return jsonify(services.list_members(project_id))


@api.post("/projects/<int:project_id>/members")
def add_member(project_id):
    return jsonify(services.add_member(project_id, _body())), 201


@api.delete("/projects/<int:project_id>/members/<int:person_id>")
def remove_member(project_id, person_id):
    return jsonify(services.remove_member(project_id, person_id))


# ------------------------------------------------------------------- tasks
@api.get("/projects/<int:project_id>/tasks")
def project_tasks(project_id):
    return jsonify(services.project_board(project_id))


@api.post("/projects/<int:project_id>/tasks")
def create_task(project_id):
    return jsonify(services.create_task(project_id, _body())), 201


@api.put("/tasks/<int:task_id>")
def update_task(task_id):
    return jsonify(services.update_task(task_id, _body()))


@api.delete("/tasks/<int:task_id>")
def delete_task(task_id):
    return jsonify(services.delete_task(task_id))


@api.put("/tasks/<int:task_id>/status")
def update_task_status(task_id):
    return jsonify(services.update_task_status(task_id, _body()))


@api.put("/tasks/<int:task_id>/assignee")
def update_task_assignee(task_id):
    return jsonify(services.update_task_assignee(task_id, _body()))


# ----------------------------------------------------------- notifications
@api.get("/notifications")
def list_notifications():
    return jsonify({
        "mailer": notifications.get_mailer().name,
        "interval_seconds": current_app.config["REMINDER_INTERVAL_SECONDS"],
        "scheduler_running": "reminder_scheduler" in current_app.extensions,
        "items": repository.list_notifications(),
    })


@api.post("/notifications/run")
def run_notifications():
    return jsonify(notifications.send_due_reminders())

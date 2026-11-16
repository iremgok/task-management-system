"""REST JSON API uç noktaları (Flask Blueprint)."""

from flask import Blueprint, jsonify, request

from . import services
from .services import ServiceError

api = Blueprint("api", __name__, url_prefix="/api")


def _body():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ServiceError("İstek gövdesi geçerli bir JSON nesnesi olmalıdır.")
    return data


@api.errorhandler(ServiceError)
def _handle_service_error(err):
    return jsonify(error=err.message), err.status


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


# ------------------------------------------------------------------ people
@api.get("/people")
def list_people():
    return jsonify(services.list_people())


@api.post("/people")
def create_person():
    return jsonify(services.create_person(_body())), 201


# ----------------------------------------------------------------- members
@api.get("/projects/<int:project_id>/members")
def list_members(project_id):
    return jsonify(services.list_members(project_id))


@api.post("/projects/<int:project_id>/members")
def add_member(project_id):
    return jsonify(services.add_member(project_id, _body())), 201


# ------------------------------------------------------------------- tasks
@api.get("/projects/<int:project_id>/tasks")
def project_tasks(project_id):
    return jsonify(services.project_board(project_id))


@api.post("/projects/<int:project_id>/tasks")
def create_task(project_id):
    return jsonify(services.create_task(project_id, _body())), 201


@api.put("/tasks/<int:task_id>/status")
def update_task_status(task_id):
    return jsonify(services.update_task_status(task_id, _body()))


@api.put("/tasks/<int:task_id>/assignee")
def update_task_assignee(task_id):
    return jsonify(services.update_task_assignee(task_id, _body()))

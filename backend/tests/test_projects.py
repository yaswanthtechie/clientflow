def register_and_login(client, email):
    response = client.post(
        "/auth/register",
        json={"email": email, "password": "TestPassword123!"},
    )
    assert response.status_code == 201, response.text

    response = client.post(
        "/auth/login",
        json={"email": email, "password": "TestPassword123!"},
    )
    assert response.status_code == 200, response.text

    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def create_client(client, headers, name="Test Client"):
    response = client.post(
        "/clients",
        headers=headers,
        json={
            "name": name,
            "email": None,
            "hourly_rate_cents": 5000,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def create_project(client, headers, client_id, name="Test Project"):
    return client.post(
        "/projects",
        headers=headers,
        json={"client_id": client_id, "name": name},
    )


def test_create_project_requires_authentication(client):
    response = client.post(
        "/projects",
        json={"client_id": 1, "name": "Unauthorized Project"},
    )
    assert response.status_code == 401


def test_create_and_list_projects_under_own_client(client):
    headers = register_and_login(client, "project-owner@example.com")
    client_id = create_client(client, headers)

    created = create_project(client, headers, client_id)
    assert created.status_code == 201, created.text

    project = created.json()
    assert project["client_id"] == client_id
    assert project["name"] == "Test Project"
    assert project["status"] == "active"
    project_id = project["id"]

    listed = client.get(
        "/projects",
        headers=headers,
        params={"client_id": client_id},
    )
    assert listed.status_code == 200, listed.text
    assert len(listed.json()) == 1
    assert listed.json()[0]["id"] == project_id


def test_cannot_create_project_under_another_users_client(client):
    user_a = register_and_login(client, "project-user-a@example.com")
    user_b = register_and_login(client, "project-user-b@example.com")
    client_id = create_client(client, user_a, name="Private Client")

    response = create_project(client, user_b, client_id)
    assert response.status_code == 404


def test_cannot_list_projects_for_another_users_client(client):
    user_a = register_and_login(client, "list-user-a@example.com")
    user_b = register_and_login(client, "list-user-b@example.com")
    client_id = create_client(client, user_a)

    response = client.get(
        "/projects",
        headers=user_b,
        params={"client_id": client_id},
    )
    assert response.status_code == 404


def test_owner_can_update_project_status_to_archived(client):
    headers = register_and_login(client, "archive-owner@example.com")
    client_id = create_client(client, headers)
    created = create_project(client, headers, client_id)
    assert created.status_code == 201, created.text
    project_id = created.json()["id"]

    updated = client.patch(
        f"/projects/{project_id}",
        headers=headers,
        json={"status": "archived"},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["status"] == "archived"

    fetched = client.get(f"/projects/{project_id}", headers=headers)
    assert fetched.status_code == 200
    assert fetched.json()["status"] == "archived"


def test_owner_can_delete_project(client):
    headers = register_and_login(client, "delete-owner@example.com")
    client_id = create_client(client, headers)
    created = create_project(client, headers, client_id)
    assert created.status_code == 201, created.text
    project_id = created.json()["id"]

    deleted = client.delete(f"/projects/{project_id}", headers=headers)
    assert deleted.status_code == 204

    fetched = client.get(f"/projects/{project_id}", headers=headers)
    assert fetched.status_code == 404


def test_other_user_cannot_get_update_or_delete_project(client):
    user_a = register_and_login(client, "private-project-owner@example.com")
    user_b = register_and_login(client, "private-project-visitor@example.com")
    client_id = create_client(client, user_a, name="Owner Client")

    created = create_project(client, user_a, client_id, name="Private Project")
    assert created.status_code == 201, created.text
    project_id = created.json()["id"]

    assert client.get(f"/projects/{project_id}", headers=user_b).status_code == 404

    assert (
        client.patch(
            f"/projects/{project_id}",
            headers=user_b,
            json={"name": "Unauthorized Rename"},
        ).status_code
        == 404
    )

    assert client.delete(f"/projects/{project_id}", headers=user_b).status_code == 404

    # Verify the owner still has access and the project was not modified.
    owner_result = client.get(f"/projects/{project_id}", headers=user_a)
    assert owner_result.status_code == 200
    assert owner_result.json()["name"] == "Private Project"


def test_project_totals_remain_after_rename_and_archive(client):
    from tests.test_tasks import create_task
    from tests.test_time_entries import create_time_entry

    headers = register_and_login(client, "project-totals-rename@example.com")
    client_id = create_client(client, headers)
    created = create_project(client, headers, client_id, "Original Project")
    assert created.status_code == 201, created.text
    project_id = created.json()["id"]

    task = create_task(client, headers, project_id, "Project totals task")
    assert task.status_code == 201, task.text

    entry = create_time_entry(client, headers, task.json()["id"], minutes=120)
    assert entry.status_code == 201, entry.text

    initial = client.get(f"/projects/{project_id}", headers=headers)
    assert initial.status_code == 200, initial.text
    assert initial.json()["total_minutes"] == 120
    assert initial.json()["billed_minutes"] == 0
    assert initial.json()["unbilled_minutes"] == 120

    renamed = client.patch(
        f"/projects/{project_id}",
        headers=headers,
        json={"name": "Renamed Project"},
    )
    assert renamed.status_code == 200, renamed.text
    assert renamed.json()["name"] == "Renamed Project"
    assert renamed.json()["total_minutes"] == 120
    assert renamed.json()["billed_minutes"] == 0
    assert renamed.json()["unbilled_minutes"] == 120

    archived = client.patch(
        f"/projects/{project_id}",
        headers=headers,
        json={"status": "archived"},
    )
    assert archived.status_code == 200, archived.text
    assert archived.json()["status"] == "archived"
    assert archived.json()["total_minutes"] == 120
    assert archived.json()["billed_minutes"] == 0
    assert archived.json()["unbilled_minutes"] == 120


def test_project_totals_exclude_another_users_time_entries(client):
    from tests.test_tasks import create_task
    from tests.test_time_entries import create_time_entry

    owner = register_and_login(client, "totals-isolation-owner@example.com")
    other_user = register_and_login(client, "totals-isolation-other@example.com")

    owner_client_id = create_client(client, owner, "Owner Client")
    owner_project_response = create_project(
        client, owner, owner_client_id, "Owner Project"
    )
    assert owner_project_response.status_code == 201, owner_project_response.text
    owner_project_id = owner_project_response.json()["id"]
    owner_task = create_task(client, owner, owner_project_id, "Owner Task")
    assert owner_task.status_code == 201, owner_task.text

    entry = create_time_entry(client, owner, owner_task.json()["id"], minutes=90)
    assert entry.status_code == 201, entry.text

    other_client_id = create_client(client, other_user, "Other Client")
    other_project_response = create_project(
        client, other_user, other_client_id, "Other Project"
    )
    assert other_project_response.status_code == 201, other_project_response.text
    other_project_id = other_project_response.json()["id"]
    other_task = create_task(client, other_user, other_project_id, "Other Task")
    assert other_task.status_code == 201, other_task.text

    owner_result = client.get(
        f"/projects/{owner_project_id}",
        headers=owner,
    )
    other_result = client.get(
        f"/projects/{other_project_id}",
        headers=other_user,
    )

    assert owner_result.status_code == 200, owner_result.text
    assert owner_result.json()["total_minutes"] == 90
    assert owner_result.json()["unbilled_minutes"] == 90

    assert other_result.status_code == 200, other_result.text
    assert other_result.json()["total_minutes"] == 0
    assert other_result.json()["billed_minutes"] == 0
    assert other_result.json()["unbilled_minutes"] == 0


def test_project_rejects_missing_required_name(client):
    headers = register_and_login(client, "project-missing-name@example.com")
    client_id = create_client(client, headers)

    response = client.post(
        "/projects",
        headers=headers,
        json={"client_id": client_id},
    )
    assert response.status_code == 422


def test_project_rejects_invalid_client_id_type(client):
    headers = register_and_login(client, "project-invalid-client-type@example.com")
    response = client.post(
        "/projects",
        headers=headers,
        json={"client_id": "not-an-id", "name": "Test Project"},
    )
    assert response.status_code == 422

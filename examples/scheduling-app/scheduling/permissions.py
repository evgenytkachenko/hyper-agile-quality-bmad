def can_view(user, appointment):
    return user["role"] == "admin" or user["id"] == appointment["client_id"]


def can_cancel(user, appointment):
    return user["role"] == "admin" or user["id"] == appointment["client_id"]

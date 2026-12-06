"""
database.py — All SQLite code (tables + functions in spec section 5.5).

Owner: Person 4
Spec: docs/PROJECT_SPEC.md

TODO:
  - init_db, create_user (bcrypt hash), verify_user, create_token, user_from_token
  - save_message (False if duplicate id), add_delivery, mark_acked, get_unacked, get_history
  - create_group, get_group_members, get_user_groups, user_exists, list_users
"""

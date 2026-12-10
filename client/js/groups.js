// Loaded after app.js. P3 owns the group list and opening the group chat.
(() => {
  const container = document.querySelector("#group-actions");
  const chat = window.chatApp;
  if (!container || !chat?.token || !chat.me) return;

  const toggle = document.createElement("button");
  toggle.type = "button";
  toggle.textContent = "New group";
  toggle.setAttribute("aria-expanded", "false");

  const form = document.createElement("form");
  form.hidden = true;

  const nameLabel = document.createElement("label");
  const name = document.createElement("input");
  name.required = true;
  nameLabel.append("Group name ", name);

  const members = document.createElement("fieldset");
  const legend = document.createElement("legend");
  legend.textContent = "Choose members";
  members.append(legend);

  const status = document.createElement("p");
  status.setAttribute("role", "status");
  const submit = document.createElement("button");
  submit.type = "submit";
  submit.textContent = "Create group";
  form.append(nameLabel, members, submit, status);
  container.append(toggle, form);

  toggle.addEventListener("click", async () => {
    form.hidden = !form.hidden;
    toggle.setAttribute("aria-expanded", String(!form.hidden));
    if (form.hidden) return;

    toggle.disabled = true;
    submit.disabled = true;
    members.replaceChildren(legend);
    status.textContent = "Loading users…";
    try {
      const users = await apiGet("/api/users", chat.token);
      for (const username of users) {
        if (username === chat.me) continue;
        const row = document.createElement("div");
        const label = document.createElement("label");
        const checkbox = document.createElement("input");
        checkbox.type = "checkbox";
        checkbox.value = username;
        label.append(checkbox, document.createTextNode(username));
        row.append(label);
        members.append(row);
      }
      status.textContent = "";
      submit.disabled = false;
      name.focus();
    } catch (error) {
      status.textContent = error.status === 401 ? "Log in again to create a group." : "Could not load users.";
    } finally {
      toggle.disabled = false;
    }
  });

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const selected = Array.from(members.querySelectorAll("input:checked"), (input) => input.value);
    submit.disabled = true;
    status.textContent = "";
    try {
      const query = new URLSearchParams({ token: chat.token });
      const response = await fetch("/api/groups?" + query, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name: name.value, members: selected }),
      });
      const group = await response.json();
      if (!response.ok) {
        throw new Error(typeof group.detail === "string" ? group.detail : "Could not create the group.");
      }
      form.reset();
      form.hidden = true;
      toggle.setAttribute("aria-expanded", "false");
      await chat.refreshGroups();
      chat.openGroup(group.id);
    } catch (error) {
      status.textContent = error.message;
    } finally {
      submit.disabled = false;
    }
  });
})();

const form = document.querySelector("#auth-form");
const errorMessage = document.querySelector("#auth-error");
const buttons = form.querySelectorAll("button");

form.addEventListener("submit", async (event) => {
    event.preventDefault();

    const action = event.submitter?.value ?? "login";
    const fields = new FormData(form);
    const username = fields.get("username").trim();
    const password = fields.get("password");
    const protocol = fields.get("protocol");

    errorMessage.textContent = "";
    buttons.forEach((button) => { button.disabled = true; });

    try {
        const response = await fetch(`/api/${action}`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ username, password }),
        });
        const result = await response.json();
        if (!response.ok || !result.ok) {
            throw new Error(typeof result.detail === "string" ? result.detail : "Unable to continue.");
        }
        localStorage.setItem("token", result.token);
        localStorage.setItem("username", username);
        localStorage.setItem("protocol", protocol);
        window.location.assign("chat.html");
    } catch (error) {
        errorMessage.textContent = error.message;
    } finally {
        buttons.forEach((button) => { button.disabled = false; });
    }
});

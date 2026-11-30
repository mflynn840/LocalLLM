(() => {
  const key = "local-open-webui-admin-session-v1";
  try {
    if (sessionStorage.getItem(key) === "ready" || sessionStorage.getItem(key) === "pending") return;
    sessionStorage.setItem(key, "pending");
  } catch {
    return;
  }

  fetch("/api/v1/auths/signin", {
    method: "POST",
    credentials: "same-origin",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email: "admin@localhost", password: "trusted-proxy" }),
  }).then((response) => {
    if (!response.ok) {
      sessionStorage.removeItem(key);
      return;
    }
    sessionStorage.setItem(key, "ready");
    window.location.replace("/");
  }).catch(() => {
    sessionStorage.removeItem(key);
  });
})();

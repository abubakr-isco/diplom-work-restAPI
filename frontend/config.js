/*
 * Адрес backend API.
 * При локальном запуске фронтенд обращается к локальному серверу Django,
 * на сайте в интернете — к API на Render.
 */
window.TASK_API_URL = ["localhost", "127.0.0.1"].includes(window.location.hostname)
  ? "http://127.0.0.1:8000"
  : "https://diplom-work-restapi.onrender.com";

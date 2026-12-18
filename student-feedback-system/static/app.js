const selectedRatings = {
  teaching_clarity: 0,
  course_content: 0,
  learning_facilities: 0,
};

let currentSession = null;
let cachedReports = [];

function showToast(message, type = "success") {
  const toast = document.getElementById("toast");
  toast.textContent = message;
  toast.className = `toast show ${type}`;
  clearTimeout(showToast._timer);
  showToast._timer = setTimeout(() => {
    toast.className = "toast";
  }, 3400);
}

function escapeHtml(text) {
  const div = document.createElement("div");
  div.textContent = text;
  return div.innerHTML;
}

function initStarGroups() {
  document.querySelectorAll(".star-group").forEach((group) => {
    const field = group.dataset.field;
    group.innerHTML = "";
    for (let i = 1; i <= 5; i++) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "star-btn";
      btn.textContent = "★";
      btn.dataset.value = String(i);
      btn.setAttribute("aria-label", `${i} stars`);
      btn.addEventListener("click", () => setRating(field, i));
      group.appendChild(btn);
    }
  });
}

function setRating(field, value) {
  selectedRatings[field] = value;
  const group = document.querySelector(`.star-group[data-field="${field}"]`);
  group.querySelectorAll(".star-btn").forEach((btn) => {
    btn.classList.toggle("filled", Number(btn.dataset.value) <= value);
  });
}

function resetRatings() {
  Object.keys(selectedRatings).forEach((field) => setRating(field, 0));
}

function updateSessionUI() {
  const authView = document.getElementById("auth-view");
  const studentView = document.getElementById("student-dashboard-view");
  const adminView = document.getElementById("admin-dashboard-view");
  const sessionPill = document.getElementById("session-pill");
  const headerAdminBtn = document.getElementById("header-admin-login-btn");

  authView.classList.add("hidden");
  studentView.classList.add("hidden");
  adminView.classList.add("hidden");

  if (!currentSession) {
    authView.classList.remove("hidden");
    sessionPill.classList.add("hidden");
    headerAdminBtn.classList.remove("hidden");
    return;
  }

  sessionPill.classList.remove("hidden");
  headerAdminBtn.classList.add("hidden");
  document.getElementById("session-text").textContent =
    `${currentSession.name} (${currentSession.usn}) — ${currentSession.role.toUpperCase()}`;

  if (currentSession.role === "admin") {
    adminView.classList.remove("hidden");
    loadAdminDashboard();
  } else {
    studentView.classList.remove("hidden");
    document.getElementById("student-banner-id").textContent =
      `${currentSession.name} (${currentSession.usn})`;
    loadCourses();
    loadMyFeedback();
  }
}

async function handleLogin(event) {
  event.preventDefault();
  const usn = document.getElementById("login-usn").value.trim();
  const password = document.getElementById("login-password").value.trim();

  if (!usn || !password) {
    showToast("Please enter both USN / Student ID and Password.", "error");
    return;
  }

  try {
    const res = await fetch("/api/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ usn, password }),
    });
    const data = await res.json();
    if (!res.ok) {
      showToast(data.error || "Invalid credentials.", "error");
      return;
    }
    currentSession = data;
    updateSessionUI();
    showToast(`Welcome back, ${data.name}!`, "success");
  } catch {
    showToast("Network error during login.", "error");
  }
}

async function handleRegister(event) {
  event.preventDefault();
  const usn = document.getElementById("reg-usn").value.trim();
  const name = document.getElementById("reg-name").value.trim();
  const password = document.getElementById("reg-password").value.trim();

  if (!usn || !password) {
    showToast("USN / Student ID and Password are required.", "error");
    return;
  }

  try {
    const res = await fetch("/api/register", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ usn, name, password }),
    });
    const data = await res.json();
    if (!res.ok) {
      showToast(data.error || "Registration failed.", "error");
      return;
    }
    showToast("Registration successful! Please log in.", "success");
    document.getElementById("register-form").reset();
    document.getElementById("login-usn").value = usn;
    document.getElementById("register-view").classList.add("hidden");
    document.getElementById("login-view").classList.remove("hidden");
  } catch {
    showToast("Network error during registration.", "error");
  }
}

async function loadCourses() {
  try {
    const res = await fetch("/api/feedback");
    const data = await res.json();
    const select = document.getElementById("course-select");
    if (Array.isArray(data.courses)) {
      const currentVal = select.value;
      select.innerHTML = '<option value="">Choose a course</option>';
      data.courses.forEach((course) => {
        const opt = document.createElement("option");
        opt.value = course;
        opt.textContent = course;
        select.appendChild(opt);
      });
      if (data.courses.includes(currentVal)) {
        select.value = currentVal;
      }
    }
  } catch {
    showToast("Failed to load courses.", "error");
  }
}

async function loadMyFeedback() {
  if (!currentSession) return;
  try {
    const res = await fetch("/api/student/my-feedback", {
      headers: { Authorization: `Bearer ${currentSession.token}` },
    });
    const data = await res.json();
    const container = document.getElementById("my-feedback-list");
    const items = data.items || [];
    if (!items.length) {
      container.innerHTML = '<p class="muted-text">You haven\'t submitted any feedback yet.</p>';
      return;
    }
    container.innerHTML = items
      .map((item) => {
        const comment = item.comments
          ? `<p class="muted-small" style="margin:0;color:#1e293b;">${escapeHtml(item.comments)}</p>`
          : `<p class="muted-small" style="margin:0;"><em>No comments provided.</em></p>`;
        return `
          <article class="report-item">
            <div class="report-top">
              <span class="course-badge" style="margin-left:0;">${escapeHtml(item.course)}</span>
              <span class="muted-small">${escapeHtml(item.created_at)} UTC</span>
            </div>
            <div class="report-scores">
              <span>Teaching: <strong>${item.teaching_clarity}/5</strong></span>
              <span>Course: <strong>${item.course_content}/5</strong></span>
              <span>Facilities: <strong>${item.learning_facilities}/5</strong></span>
            </div>
            ${comment}
          </article>
        `;
      })
      .join("");
  } catch {
    showToast("Failed to load your submissions.", "error");
  }
}

async function handleFeedbackSubmit(event) {
  event.preventDefault();
  if (!currentSession || currentSession.role !== "student") {
    showToast("Please sign in as a student to submit feedback.", "error");
    return;
  }

  const course = document.getElementById("course-select").value.trim();
  if (!course) {
    showToast("Please select a course.", "error");
    return;
  }

  for (const field of ["teaching_clarity", "course_content", "learning_facilities"]) {
    if (!selectedRatings[field]) {
      showToast("Please rate all three categories (1–5 stars).", "error");
      return;
    }
  }

  const payload = {
    course,
    teaching_clarity: selectedRatings.teaching_clarity,
    course_content: selectedRatings.course_content,
    learning_facilities: selectedRatings.learning_facilities,
    comments: document.getElementById("feedback-comments").value.trim(),
  };

  try {
    const res = await fetch("/api/feedback", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${currentSession.token}`,
      },
      body: JSON.stringify(payload),
    });
    const data = await res.json();
    if (!res.ok) {
      showToast(data.error || "Failed to submit feedback.", "error");
      return;
    }
    event.target.reset();
    resetRatings();
    showToast("Feedback saved successfully!", "success");
    loadMyFeedback();
  } catch {
    showToast("Network error while submitting feedback.", "error");
  }
}

async function loadAdminDashboard() {
  if (!currentSession || currentSession.role !== "admin") return;

  try {
    const res = await fetch("/api/admin/reports", {
      headers: { Authorization: `Bearer ${currentSession.token}` },
    });
    const data = await res.json();
    if (!res.ok) {
      showToast(data.error || "Unauthorized.", "error");
      return;
    }

    const { stats, courses, items } = data;
    document.getElementById("stat-responses").textContent = String(stats.total_responses).padStart(2, "0");
    document.getElementById("stat-courses").textContent = String(stats.total_courses).padStart(2, "0");

    document.getElementById("bar-teaching").style.width = `${Math.round((stats.avg_teaching / 5) * 100)}%`;
    document.getElementById("bar-course").style.width = `${Math.round((stats.avg_course / 5) * 100)}%`;
    document.getElementById("bar-facilities").style.width = `${Math.round((stats.avg_facilities / 5) * 100)}%`;

    cachedReports = items || [];
    const filterSelect = document.getElementById("report-filter-course");
    const currentFilter = filterSelect.value;
    filterSelect.innerHTML =
      '<option value="ALL">All Courses</option>' +
      (courses || []).map((c) => `<option value="${escapeHtml(c)}">${escapeHtml(c)}</option>`).join("");
    if ((courses || []).includes(currentFilter)) {
      filterSelect.value = currentFilter;
    }

    renderReports(cachedReports);
  } catch {
    showToast("Failed to load Admin Dashboard.", "error");
  }
}

function renderReports(items) {
  const filter = document.getElementById("report-filter-course").value;
  const filtered = filter === "ALL" ? items : items.filter((i) => i.course === filter);
  const container = document.getElementById("reports-list");

  if (!filtered.length) {
    container.innerHTML = '<p class="muted-text">No feedback records found.</p>';
    return;
  }

  container.innerHTML = filtered
    .map((item) => {
      const comment = item.comments
        ? `<p class="muted-small" style="margin:0;color:#1e293b;">${escapeHtml(item.comments)}</p>`
        : `<p class="muted-small" style="margin:0;"><em>No comments provided.</em></p>`;
      return `
        <article class="report-item">
          <div class="report-top">
            <div>
              <strong>${escapeHtml(item.usn)}</strong>
              <span class="course-badge">${escapeHtml(item.course)}</span>
            </div>
            <div>
              <span class="muted-small">${escapeHtml(item.created_at)} UTC</span>
              <button type="button" class="delete-btn" data-id="${item.id}">Delete</button>
            </div>
          </div>
          <div class="report-scores">
            <span>Teaching clarity: <strong>${item.teaching_clarity}/5</strong></span>
            <span>Course content: <strong>${item.course_content}/5</strong></span>
            <span>Learning facilities: <strong>${item.learning_facilities}/5</strong></span>
          </div>
          ${comment}
        </article>
      `;
    })
    .join("");

  container.querySelectorAll(".delete-btn").forEach((btn) => {
    btn.addEventListener("click", () => deleteReportItem(btn.dataset.id));
  });
}

async function deleteReportItem(id) {
  try {
    const res = await fetch(`/api/feedback/${id}`, {
      method: "DELETE",
      headers: { Authorization: `Bearer ${currentSession.token}` },
    });
    if (!res.ok) {
      showToast("Could not delete feedback entry.", "error");
      return;
    }
    showToast("Feedback entry deleted.", "success");
    await loadAdminDashboard();
  } catch {
    showToast("Network error while deleting.", "error");
  }
}

function logout() {
  currentSession = null;
  updateSessionUI();
  showToast("Signed out.", "success");
}

document.addEventListener("DOMContentLoaded", () => {
  initStarGroups();
  updateSessionUI();

  document.getElementById("login-form").addEventListener("submit", handleLogin);
  document.getElementById("register-form").addEventListener("submit", handleRegister);
  document.getElementById("feedback-form").addEventListener("submit", handleFeedbackSubmit);

  document.getElementById("toggle-register-btn").addEventListener("click", () => {
    document.getElementById("login-view").classList.add("hidden");
    document.getElementById("register-view").classList.remove("hidden");
  });

  document.getElementById("back-to-login-btn").addEventListener("click", () => {
    document.getElementById("register-view").classList.add("hidden");
    document.getElementById("login-view").classList.remove("hidden");
  });

  document.getElementById("demo-student-btn").addEventListener("click", () => {
    document.getElementById("login-usn").value = "1MS22CS001";
    document.getElementById("login-password").value = "student123";
  });

  document.getElementById("demo-student2-btn").addEventListener("click", () => {
    document.getElementById("login-usn").value = "1MS22CS002";
    document.getElementById("login-password").value = "student123";
  });

  document.getElementById("demo-admin-btn").addEventListener("click", () => {
    document.getElementById("login-usn").value = "admin";
    document.getElementById("login-password").value = "admin123";
  });

  document.getElementById("logout-btn").addEventListener("click", logout);

  document.getElementById("report-filter-course").addEventListener("change", () => {
    renderReports(cachedReports);
  });

  document.getElementById("header-admin-login-btn").addEventListener("click", () => {
    document.getElementById("admin-login-modal").classList.remove("hidden");
  });
  document.getElementById("close-admin-modal-btn").addEventListener("click", () => {
    document.getElementById("admin-login-modal").classList.add("hidden");
  });
  document.getElementById("admin-login-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const usn = document.getElementById("admin-usn").value.trim();
    const password = document.getElementById("admin-password").value.trim();
    try {
      const res = await fetch("/api/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ usn, password }),
      });
      const data = await res.json();
      if (!res.ok || data.role !== "admin") {
        showToast(data.error || "Invalid admin credentials.", "error");
        return;
      }
      currentSession = data;
      updateSessionUI();
      document.getElementById("admin-login-modal").classList.add("hidden");
      showToast("Signed in as Faculty Admin.", "success");
    } catch {
      showToast("Network error during admin login.", "error");
    }
  });

  document.getElementById("admin-add-subject-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    if (!currentSession || currentSession.role !== "admin") {
      showToast("Admin login required to add subjects.", "error");
      return;
    }
    const input = document.getElementById("new-subject-name");
    const name = input.value.trim();
    if (!name) {
      showToast("Please enter a subject name.", "error");
      return;
    }
    try {
      const res = await fetch("/api/admin/courses", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${currentSession.token}`,
        },
        body: JSON.stringify({ name }),
      });
      const data = await res.json();
      if (!res.ok) {
        showToast(data.error || "Could not add subject.", "error");
        return;
      }
      input.value = "";
      showToast(`Subject '${data.name}' added!`, "success");
      loadAdminDashboard();
    } catch {
      showToast("Network error while adding subject.", "error");
    }
  });
});

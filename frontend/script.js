const API = "http://127.0.0.1:8000";

let token = localStorage.getItem("token");
let currentUser = null;
let currentFolder = "";
let currentFolders = [];
let currentFiles = [];
let shareTarget = null;

function authHeader() {
  return token ? { Authorization: `Bearer ${token}` } : {};
}

async function api(path, options = {}) {
  const headers = options.headers || {};
  Object.assign(headers, authHeader());

  const res = await fetch(API + path, { ...options, headers });

  if (!res.ok) {
    let msg = "Error";
    try {
      const err = await res.json();
      msg = err.detail || msg;
    } catch (_) {}

    if (res.status === 401) {
      localStorage.removeItem("token");
      token = null;
      currentUser = null;
      currentFolder = "";
      showPage("auth");
    }

    throw new Error(msg);
  }

  return res;
}

function toast(message, type = "success") {
  const el = document.getElementById("toast");
  el.textContent = `${type === "success" ? "✅" : "⚠️"} ${message}`;
  el.classList.remove("hidden");
  setTimeout(() => el.classList.add("hidden"), 2600);
}

function showPage(id) {
  document.querySelectorAll(".page").forEach(page => page.classList.remove("active"));

  const page = document.getElementById(id);
  if (!page) {
    toast("Page tidak ditemukan: " + id, "error");
    return;
  }

  page.classList.add("active");

  document.querySelectorAll(".nav").forEach(btn => {
    btn.classList.toggle("active", btn.dataset.page === id);
  });

  if (id === "auth") return;

  if (!token || !currentUser) {
    showPage("auth");
    return;
  }

  if (id === "dashboard") refreshDashboard();
  if (id === "myDrive") loadDrive();
  if (id === "shared") loadSharedWithMe();
  if (id === "audit") loadAudit();
}

function switchAuth(id) {
  document.getElementById("loginBox").classList.add("hidden");
  document.getElementById("registerBox").classList.add("hidden");
  document.getElementById(id).classList.remove("hidden");

  document.getElementById("loginTab").classList.toggle("active", id === "loginBox");
  document.getElementById("registerTab").classList.toggle("active", id === "registerBox");
}

async function register() {
  const data = {
    full_name: document.getElementById("regFullName").value.trim(),
    username: document.getElementById("regUsername").value.trim(),
    email: document.getElementById("regEmail").value.trim(),
    password: document.getElementById("regPassword").value
  };

  try {
    const res = await fetch(API + "/auth/register", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(data)
    });

    if (!res.ok) {
      const err = await res.json();
      throw new Error(err.detail || "Register gagal");
    }

    document.getElementById("authMsg").style.color = "green";
    document.getElementById("authMsg").innerText = "Register berhasil. Silakan login.";
    switchAuth("loginBox");
    toast("Register berhasil");
  } catch (e) {
    document.getElementById("authMsg").style.color = "red";
    document.getElementById("authMsg").innerText = e.message;
  }
}

async function login() {
  const form = new URLSearchParams();
  form.append("username", document.getElementById("loginUsername").value.trim());
  form.append("password", document.getElementById("loginPassword").value);

  try {
    const res = await fetch(API + "/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/x-www-form-urlencoded" },
      body: form
    });

    if (!res.ok) {
      const err = await res.json();
      throw new Error(err.detail || "Login gagal");
    }

    const data = await res.json();
    token = data.access_token;
    localStorage.setItem("token", token);

    await loadMe();
    toast("Login berhasil");
  } catch (e) {
    document.getElementById("authMsg").style.color = "red";
    document.getElementById("authMsg").innerText = e.message;
  }
}

async function loadMe() {
  if (!token) {
    showPage("auth");
    return;
  }

  try {
    const res = await api("/auth/me");
    currentUser = await res.json();
    currentFolder = currentUser.username;

    document.getElementById("userInfo").innerText = currentUser.full_name;
    document.getElementById("userRole").innerText = `@${currentUser.username} • ${currentUser.role}`;
    document.getElementById("userAvatar").innerText = currentUser.full_name.charAt(0).toUpperCase();

    const auditBtn = document.getElementById("auditBtn");
    auditBtn.style.display = currentUser.role === "admin" ? "flex" : "none";

    showPage("dashboard");
  } catch (e) {
    logout();
  }
}

function logout() {
  localStorage.removeItem("token");
  token = null;
  currentUser = null;
  currentFolder = "";
  window.location.reload();
}

async function refreshDashboard() {
  if (!token || !currentUser) return;

  try {
    const fileRes = await api("/files");
    const files = await fileRes.json();

    const sharedRes = await api("/shared-with-me");
    const shared = await sharedRes.json();

    document.getElementById("statFiles").innerText = files.length;
    document.getElementById("statShared").innerText = shared.length;
  } catch (e) {
    console.warn(e.message);
  }
}

function goRoot() {
  if (!currentUser) {
    showPage("auth");
    return;
  }
  currentFolder = currentUser.username;
  loadDrive();
}

function goUp() {
  if (!currentUser) {
    showPage("auth");
    return;
  }
  if (!currentFolder || currentFolder === currentUser.username) return;

  const parts = currentFolder.split("/");
  parts.pop();
  currentFolder = parts.join("/");
  loadDrive();
}

async function createFolder() {
  const folderName = document.getElementById("folderName").value.trim();

  if (!folderName) {
    toast("Nama folder tidak boleh kosong", "error");
    return;
  }

  try {
    await api("/folders", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ folder_name: folderName, parent_path: currentFolder })
    });

    document.getElementById("folderName").value = "";
    toast("Folder berhasil dibuat");
    loadDrive();
  } catch (e) {
    toast(e.message, "error");
  }
}

async function loadDrive() {
  if (!token || !currentUser) {
    showPage("auth");
    return;
  }

  renderBreadcrumb();

  try {
    const query = encodeURIComponent(currentFolder);
    const res = await api(`/drive?folder_path=${query}`);
    const data = await res.json();

    currentFolders = data.folders || [];
    currentFiles = data.files || [];

    renderFolders(currentFolders);
    renderMyFiles(currentFiles);
  } catch (e) {
    toast(e.message, "error");
  }
}

function renderBreadcrumb() {
  const breadcrumbNav = document.getElementById("breadcrumbNav");
  breadcrumbNav.innerHTML = "";

  const parts = currentFolder.split("/");
  
  parts.forEach((part, index) => {
    if (index > 0) {
      const separator = document.createElement("span");
      separator.className = "breadcrumb-separator";
      separator.textContent = "/";
      breadcrumbNav.appendChild(separator);
    }

    const btn = document.createElement("button");
    btn.className = "breadcrumb-btn";
    
    if (index === parts.length - 1) {
      btn.classList.add("current");
      btn.textContent = part;
      btn.disabled = true;
    } else {
      const pathUpToHere = parts.slice(0, index + 1).join("/");
      btn.textContent = part;
      btn.onclick = () => {
        currentFolder = pathUpToHere;
        loadDrive();
      };
    }
    
    breadcrumbNav.appendChild(btn);
  });
}

function renderFolders(folders) {
  const folderList = document.getElementById("folderList");
  folderList.innerHTML = "";

  if (!folders.length) {
    folderList.innerHTML = `<div class="empty">Belum ada folder.</div>`;
    return;
  }

  folders.forEach(folder => {
    const div = document.createElement("div");
    div.className = "folder-card searchable";
    div.dataset.name = `${folder.folder_name} ${folder.folder_path}`.toLowerCase();

    div.innerHTML = `
      <div class="folder-click" onclick="openFolder('${escapeAttr(folder.folder_path)}')">
        <div class="folder-icon">📁</div>
        <h3>${escapeHtml(folder.folder_name)}</h3>
        <p>${escapeHtml(folder.folder_path)}</p>
      </div>
      <div class="file-actions">
        <button onclick="openShareModal('folder', '${folder.folder_id}', '${escapeAttr(folder.folder_name)}')">Add Member</button>
      </div>
    `;

    folderList.appendChild(div);
  });
}

function openFolder(folderPath) {
  currentFolder = folderPath;
  loadDrive();
}

function renderMyFiles(files) {
  const fileList = document.getElementById("myFileList");
  fileList.innerHTML = "";

  if (!files.length) {
    fileList.innerHTML = `<div class="empty">Belum ada file.</div>`;
    return;
  }

  files.forEach(file => fileList.appendChild(fileCard(file, "owner")));
}

async function uploadFile() {
  const fileInput = document.getElementById("fileInput");
  const file = fileInput.files[0];

  if (!file) {
    toast("Pilih file dulu", "error");
    return;
  }

  const form = new FormData();
  form.append("folder_path", currentFolder);
  form.append("file", file);

  try {
    await api("/files/upload", { method: "POST", body: form });

    fileInput.value = "";
    toast("File berhasil diupload");
    loadDrive();
    refreshDashboard();
  } catch (e) {
    toast(e.message, "error");
  }
}

function fileCard(file, permission) {
  const div = document.createElement("div");
  div.className = "file-card searchable";
  div.dataset.name = `${file.original_name} ${file.folder_path} ${permission}`.toLowerCase();

  const canEdit = permission === "owner" || permission === "editor";
  const isOwner = permission === "owner";

  div.innerHTML = `
    <div>
      <div class="file-title">
        <div class="file-icon">📄</div>
        <div>
          <h3>${escapeHtml(file.original_name)}</h3>
          <p>${escapeHtml(file.folder_path)}</p>
        </div>
      </div>
      <div class="file-meta">
        <span class="badge ${permission}">${permission}</span>
        <span class="badge">Owner ID: ${file.owner_id}</span>
        <span class="badge">${formatBytes(file.size_bytes || 0)}</span>
      </div>
    </div>
    <div class="file-actions">
      <button onclick="downloadFile('${file.file_id}', '${escapeAttr(file.original_name)}')">Download</button>
      ${canEdit ? `<button onclick="renameFile('${file.file_id}')">Rename</button><button onclick="moveFile('${file.file_id}')">Move</button>` : ""}
      ${isOwner ? `<button onclick="openShareModal('file', '${file.file_id}', '${escapeAttr(file.original_name)}')">Add Member</button><button class="danger" onclick="deleteFile('${file.file_id}')">Delete</button>` : ""}
    </div>
  `;

  return div;
}

async function downloadFile(fileId, fileName) {
  try {
    const res = await api(`/files/download/${fileId}`);
    const blob = await res.blob();

    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");

    a.href = url;
    a.download = fileName;
    a.click();

    URL.revokeObjectURL(url);
    toast("Download dimulai");
  } catch (e) {
    toast(e.message, "error");
  }
}

async function renameFile(fileId) {
  const newName = prompt("Nama baru:");
  if (!newName) return;

  try {
    await api(`/files/${fileId}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ new_name: newName })
    });

    toast("File berhasil direname");
    loadDrive();
    loadSharedWithMe(false);
  } catch (e) {
    toast(e.message, "error");
  }
}

async function moveFile(fileId) {
  const newPath = prompt("Pindah ke folder path:", currentFolder);
  if (!newPath) return;

  try {
    await api(`/files/${fileId}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ new_folder_path: newPath })
    });

    toast("File berhasil dipindah");
    loadDrive();
    loadSharedWithMe(false);
  } catch (e) {
    toast(e.message, "error");
  }
}

async function deleteFile(fileId) {
  if (!confirm("Hapus file ini?")) return;

  try {
    await api(`/files/${fileId}`, { method: "DELETE" });
    toast("File berhasil dihapus");
    loadDrive();
    refreshDashboard();
  } catch (e) {
    toast(e.message, "error");
  }
}

function openShareModal(targetType, targetId, targetName) {
  shareTarget = { targetType, targetId, targetName };
  document.getElementById("shareEmail").value = "";
  document.getElementById("sharePermission").value = "viewer";
  document.getElementById("shareTargetLabel").innerText = `${targetType.toUpperCase()}: ${targetName}`;
  document.getElementById("shareModal").classList.remove("hidden");
}

function closeShareModal() {
  document.getElementById("shareModal").classList.add("hidden");
  shareTarget = null;
}

async function submitShare() {
  if (!shareTarget) return;

  const email = document.getElementById("shareEmail").value.trim();
  const permission = document.getElementById("sharePermission").value;

  if (!email) {
    toast("Email tidak boleh kosong", "error");
    return;
  }

  try {
    await api("/share", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        target_type: shareTarget.targetType,
        target_id: shareTarget.targetId,
        email,
        permission
      })
    });

    closeShareModal();
    toast("Member berhasil ditambahkan");
  } catch (e) {
    toast(e.message, "error");
  }
}

async function loadSharedWithMe(showError = true) {
  if (!token || !currentUser) {
    showPage("auth");
    return;
  }

  try {
    const res = await api("/shared-with-me");
    const items = await res.json();

    const list = document.getElementById("sharedList");
    list.innerHTML = "";

    if (!items.length) {
      list.innerHTML = `<div class="empty">Belum ada file/folder yang dibagikan ke kamu.</div>`;
      return;
    }

    items.forEach(item => {
      if (item.type === "file") {
        list.appendChild(fileCard(item.data, item.permission));
      }

      if (item.type === "folder") {
        const folder = item.data;
        const div = document.createElement("div");
        div.className = "folder-card searchable";
        div.dataset.name = `${folder.folder_name} ${folder.folder_path} ${item.permission}`.toLowerCase();

        div.innerHTML = `
          <div class="folder-click" onclick="openSharedFolder('${escapeAttr(folder.folder_path)}')">
            <div class="folder-icon">📁</div>
            <h3>${escapeHtml(folder.folder_name)}</h3>
            <p>${escapeHtml(folder.folder_path)}</p>
            <span class="badge ${item.permission}">${item.permission}</span>
          </div>
        `;

        list.appendChild(div);
      }
    });

    refreshDashboard();
  } catch (e) {
    if (showError) toast(e.message, "error");
  }
}

function openSharedFolder(folderPath) {
  currentFolder = folderPath;
  showPage("myDrive");
}

async function loadAudit() {
  try {
    const res = await api("/audit");
    const logs = await res.json();

    const tbody = document.getElementById("auditTable");
    tbody.innerHTML = "";

    if (!logs.length) {
      tbody.innerHTML = `<tr><td colspan="6">Belum ada audit log.</td></tr>`;
      return;
    }

    logs.forEach(log => {
      const tr = document.createElement("tr");
      tr.innerHTML = `
        <td>${formatDate(log.created_at)}</td>
        <td>${log.user_id || "-"}</td>
        <td><b>${escapeHtml(log.action)}</b></td>
        <td>${escapeHtml(log.status)}</td>
        <td>${escapeHtml(log.target_type || "-")} ${escapeHtml(log.target_id || "")}</td>
        <td>${escapeHtml(log.detail || "-")}</td>
      `;
      tbody.appendChild(tr);
    });
  } catch (e) {
    toast(e.message, "error");
  }
}

function filterCurrentView() {
  const keyword = document.getElementById("searchInput").value.toLowerCase();
  document.querySelectorAll(".searchable").forEach(el => {
    const name = el.dataset.name || "";
    el.style.display = name.includes(keyword) ? "" : "none";
  });
}

function formatBytes(bytes) {
  if (!bytes) return "0 B";
  const sizes = ["B", "KB", "MB", "GB"];
  const i = Math.floor(Math.log(bytes) / Math.log(1024));
  return `${(bytes / Math.pow(1024, i)).toFixed(2)} ${sizes[i]}`;
}

function formatDate(value) {
  if (!value) return "-";
  return new Date(value).toLocaleString("id-ID");
}

function escapeHtml(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

function escapeAttr(value) {
  return String(value)
    .replaceAll("\\", "\\\\")
    .replaceAll("'", "\\'")
    .replaceAll('"', "&quot;");
}

loadMe();

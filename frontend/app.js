// Attach the API key to write requests. The key is asked for once and kept in localStorage.
const _fetch = window.fetch.bind(window);
window.fetch = async (url, opts = {}) => {
  const method = (opts.method || "GET").toUpperCase();
  if (method !== "GET" && String(url).startsWith("/api/")) {
    let key = localStorage.getItem("nexus_api_key");
    if (!key) {
      key = prompt("Enter your NEXUS API key") || "";
      localStorage.setItem("nexus_api_key", key);
    }
    opts.headers = { ...(opts.headers || {}), "X-API-Key": key };
    const res = await _fetch(url, opts);
    if (res.status === 401) localStorage.removeItem("nexus_api_key");
    return res;
  }
  return _fetch(url, opts);
};

/**
 * NEXUS Autonomous Software Engineering Orchestrator
 * Client Application Logic (Final Product Phase 9)
 * Zero mock data — real REST API and real-time SSE execution stream.
 */

let activeMissionId = null;
let eventSource = null;
let pollInterval = null;
let cachedDemoTasks = [];
let selectedDemoRepo = null;
let currentDifficultyFilter = "ALL";

// All 12 lifecycle states in canonical order
const ALL_STATES = [
  "PLAN", "IMPLEMENT", "TEST", "DEPLOY", "OBSERVE", "VERIFY",
  "RELEASE", "DIAGNOSE", "REPAIR", "ROLLBACK", "FAILED", "CANCELLED"
];

document.addEventListener("DOMContentLoaded", () => {
  checkSystemHealth();
  loadDemoRepositories();
  loadDemoTasks();
  loadHistory();

  // Periodically refresh system health
  setInterval(checkSystemHealth, 30000);
});

/* ==============================================================================
   Tab Navigation & Workflow Switching
   ============================================================================== */
function switchTab(tabName) {
  document.querySelectorAll(".tab-pane").forEach(el => el.classList.remove("active"));
  document.querySelectorAll(".nav-btn").forEach(el => el.classList.remove("active"));

  const targetPane = document.getElementById(`tab-${tabName}`);
  const targetBtn = document.getElementById(`nav-btn-${tabName}`);

  if (targetPane) targetPane.classList.add("active");
  if (targetBtn) targetBtn.classList.add("active");

  if (tabName === "history") {
    loadHistory();
  } else if (tabName === "demo") {
    loadDemoRepositories();
    loadDemoTasks();
  }
}

/* ==============================================================================
   System Health & Substrate Indicators
   ============================================================================== */
async function checkSystemHealth() {
  try {
    const res = await fetch("/api/v1/health/ready");
    if (!res.ok) throw new Error("Health check failed");
    const data = await res.json();

    const dotDocker = document.getElementById("dot-docker");
    const lblDocker = document.getElementById("lbl-docker");
    if (data.docker_available) {
      dotDocker.className = "status-dot online";
      lblDocker.textContent = "Online";
    } else {
      dotDocker.className = "status-dot offline";
      lblDocker.textContent = "Unavailable";
    }

    const dotLlm = document.getElementById("dot-llm");
    const lblLlm = document.getElementById("lbl-llm");
    if (data.llm_configured) {
      dotLlm.className = "status-dot online";
      lblLlm.textContent = data.model || "Configured";
    } else {
      dotLlm.className = "status-dot online";
      lblLlm.textContent = data.model || "Deterministic Substrate";
    }
  } catch (err) {
    console.error("Health check error:", err);
  }
}

/* ==============================================================================
   Build New Project Workflow
   ============================================================================== */
function applyBuildPrompt(promptText) {
  const descEl = document.getElementById("input-build-desc");
  if (descEl) descEl.value = promptText;
}

async function handleBuildNew(event) {
  event.preventDefault();
  const descInput = document.getElementById("input-build-desc");
  const nameInput = document.getElementById("input-build-name");
  const btn = document.getElementById("btn-submit-build");

  const description = descInput.value.trim();
  const projectName = nameInput ? nameInput.value.trim() : null;

  const criteria = [];
  document.querySelectorAll("#build-criteria-container .criteria-input").forEach(input => {
    if (input.value.trim()) criteria.push(input.value.trim());
  });

  if (!description) {
    alert("Please enter a project description.");
    return;
  }

  btn.disabled = true;
  btn.innerHTML = `Synthesizing project & initiating mission...`;

  try {
    const res = await fetch("/api/v1/build-new", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        description,
        project_name: projectName || undefined,
        acceptance_criteria: criteria.length > 0 ? criteria : undefined,
      }),
    });

    if (!res.ok) {
      const err = await res.json();
      throw new Error(err.detail || "Failed to start Build New project");
    }

    const mission = await res.json();
    activeMissionId = mission.mission_id;

    // Switch to active execution tab and connect real-time SSE stream
    switchTab("active");
    setupActiveMissionView(mission);
    connectSSE(mission.mission_id);
  } catch (err) {
    alert(`Error launching Build New mission: ${err.message}`);
  } finally {
    btn.disabled = false;
    btn.innerHTML = `<svg width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24"><polygon points="5 3 19 12 5 21 5 3"/></svg> Start Build New Project`;
  }
}

/* ==============================================================================
   Demo Catalog Workflow (6 Repositories + 20 Tasks)
   ============================================================================== */
async function loadDemoRepositories() {
  const container = document.getElementById("demo-repos-container");
  if (!container) return;

  try {
    const res = await fetch("/api/v1/demo/repositories");
    if (!res.ok) throw new Error("Failed to load demo repositories");
    const repos = await res.json();

    container.innerHTML = repos.map(r => `
      <div class="repo-card ${selectedDemoRepo === r.name ? 'selected' : ''}" onclick="selectDemoRepo('${r.name}')">
        <div class="repo-card-header">
          <div class="repo-card-title">${escapeHtml(r.name)}</div>
          <span class="repo-tech-pill">${escapeHtml(r.technology)}</span>
        </div>
        <div class="repo-card-summary">${escapeHtml(r.summary)}</div>
        <div class="repo-card-footer">
          <span>Commit: <code>${(r.canonical_base_commit || '').slice(0, 8)}</code></span>
          <span style="color: var(--accent-blue);">Select →</span>
        </div>
      </div>
    `).join("");
  } catch (err) {
    container.innerHTML = `<div style="color: var(--accent-rose); font-size: 0.85rem;">Failed to load demo repositories: ${err.message}</div>`;
  }
}

function selectDemoRepo(repoName) {
  if (selectedDemoRepo === repoName) {
    selectedDemoRepo = null; // Toggle off filter
  } else {
    selectedDemoRepo = repoName;
  }
  loadDemoRepositories();
  renderDemoTasks();
}

async function loadDemoTasks() {
  try {
    const res = await fetch("/api/v1/demo/tasks");
    if (!res.ok) throw new Error("Failed to load demo tasks");
    cachedDemoTasks = await res.json();
    renderDemoTasks();
  } catch (err) {
    const container = document.getElementById("demo-tasks-container");
    if (container) {
      container.innerHTML = `<div style="color: var(--accent-rose); font-size: 0.85rem;">Failed to load tasks: ${err.message}</div>`;
    }
  }
}

function filterDemoTasks(diff) {
  currentDifficultyFilter = diff;
  document.querySelectorAll("#demo-diff-filters button").forEach(btn => {
    btn.classList.toggle("active", btn.textContent.toUpperCase().includes(diff));
  });
  renderDemoTasks();
}

function renderDemoTasks() {
  const container = document.getElementById("demo-tasks-container");
  if (!container) return;

  let filtered = cachedDemoTasks;
  if (selectedDemoRepo) {
    filtered = filtered.filter(t => t.repository === selectedDemoRepo);
  }
  if (currentDifficultyFilter !== "ALL") {
    filtered = filtered.filter(t => t.difficulty === currentDifficultyFilter);
  }

  if (filtered.length === 0) {
    container.innerHTML = `<div style="padding: 1.5rem; text-align: center; color: var(--text-muted); font-size: 0.85rem;">No tasks match the active filters.</div>`;
    return;
  }

  container.innerHTML = filtered.map(t => {
    const diffClass = `badge-diff-${t.difficulty.toLowerCase().replace(" ", "-")}`;
    return `
      <div class="task-card">
        <div class="task-info">
          <div class="task-title-row">
            <span class="hero-badge ${diffClass}" style="margin: 0;">${t.difficulty}</span>
            <span class="task-title">${escapeHtml(t.title)}</span>
            <span style="font-family: var(--font-mono); font-size: 0.72rem; color: var(--text-muted);">[${t.repository}]</span>
          </div>
          <div class="task-desc">${escapeHtml(t.description)}</div>
          <div class="task-criteria-chips">
            ${(t.acceptance_criteria || []).map(c => `<span class="criteria-chip">${escapeHtml(c)}</span>`).join("")}
          </div>
        </div>
        <div>
          <button class="btn btn-secondary" style="white-space: nowrap; font-size: 0.85rem; padding: 0.45rem 1rem;" onclick="startDemoTask('${t.task_id}', this)">
            Start Demo →
          </button>
        </div>
      </div>
    `;
  }).join("");
}

async function startDemoTask(taskId, btnEl) {
  if (btnEl) {
    btnEl.disabled = true;
    btnEl.textContent = "Launching...";
  }

  try {
    const res = await fetch("/api/v1/demo/start", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ task_id: taskId }),
    });

    if (!res.ok) {
      const err = await res.json();
      throw new Error(err.detail || "Failed to start demo mission");
    }

    const mission = await res.json();
    activeMissionId = mission.mission_id;

    // Transition to active execution tab
    switchTab("active");
    setupActiveMissionView(mission);
    connectSSE(mission.mission_id);
  } catch (err) {
    alert(`Error starting demo mission: ${err.message}`);
    if (btnEl) {
      btnEl.disabled = false;
      btnEl.textContent = "Start Demo →";
    }
  }
}

/* ==============================================================================
   Existing Repository Workflow
   ============================================================================== */
async function handleValidateRepo() {
  const pathInput = document.getElementById("input-repo-path");
  const feedback = document.getElementById("repo-validation-feedback");
  const path = pathInput.value.trim();

  if (!path) {
    feedback.style.display = "block";
    feedback.innerHTML = `<span style="color: var(--accent-rose);">Please specify a local directory path.</span>`;
    return;
  }

  feedback.style.display = "block";
  feedback.innerHTML = `<span style="color: var(--text-muted);">Validating repository workspace...</span>`;

  try {
    const res = await fetch("/api/v1/validate-repository", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ path }),
    });
    const data = await res.json();

    if (data.valid) {
      feedback.innerHTML = `
        <div style="padding: 0.5rem 0.75rem; background: rgba(92, 201, 138, 0.1); border: 1px solid var(--accent-green); border-radius: var(--radius-sm); font-size: 0.82rem; color: #34d399;">
          <strong>Valid Git Repository Verified</strong><br>
          Branch: <code>${data.current_branch}</code> | Head: <code>${(data.head_commit || "").slice(0, 10)}</code> | Files: ${data.file_count} | Clean: ${data.is_clean ? "Yes" : "Modified"}
        </div>
      `;
    } else {
      feedback.innerHTML = `
        <div style="padding: 0.5rem 0.75rem; background: rgba(229, 72, 77, 0.1); border: 1px solid var(--accent-rose); border-radius: var(--radius-sm); font-size: 0.82rem; color: #f87171;">
          <strong>Invalid Repository:</strong> ${escapeHtml(data.error)}
        </div>
      `;
    }
  } catch (err) {
    feedback.innerHTML = `<span style="color: var(--accent-rose);">Validation request failed: ${err.message}</span>`;
  }
}

function addCriteriaTo(containerId) {
  const container = document.getElementById(containerId);
  const div = document.createElement("div");
  div.className = "criteria-item";
  div.innerHTML = `
    <input class="form-input criteria-input" type="text" placeholder="Enter measurable acceptance criterion" required>
    <button type="button" class="btn btn-secondary" onclick="removeCriteria(this)" aria-label="Remove criterion" title="Remove">&times;</button>
  `;
  container.appendChild(div);
}

function removeCriteria(button) {
  const item = button.closest(".criteria-item");
  const parent = item.parentElement;
  if (parent.querySelectorAll(".criteria-item").length > 1) {
    item.remove();
  }
}

async function handleCreateMission(event) {
  event.preventDefault();
  const title = document.getElementById("input-title").value.trim();
  const repoPath = document.getElementById("input-repo-path").value.trim();

  const criteria = [];
  document.querySelectorAll("#criteria-container .criteria-input").forEach(input => {
    if (input.value.trim()) criteria.push(input.value.trim());
  });

  const payload = {
    title,
    mode: "existing_repo",
    repository_source: { type: "local_path", path: repoPath },
    acceptance_criteria: criteria,
  };

  const btn = document.getElementById("btn-submit-mission");
  btn.disabled = true;
  btn.textContent = "Creating mission & isolating workspace...";

  try {
    const res = await fetch("/api/v1/missions", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });

    if (!res.ok) {
      const err = await res.json();
      throw new Error(err.detail || "Failed to create mission");
    }

    const mission = await res.json();
    activeMissionId = mission.mission_id;

    // Start execution
    await fetch(`/api/v1/missions/${mission.mission_id}/start`, { method: "POST" });

    switchTab("active");
    setupActiveMissionView(mission);
    connectSSE(mission.mission_id);
  } catch (err) {
    alert(`Error: ${err.message}`);
  } finally {
    btn.disabled = false;
    btn.textContent = "Initialize and Start Repository Mission";
  }
}

/* ==============================================================================
   Active Mission Execution Control & Live SSE Stream
   ============================================================================== */
function setupActiveMissionView(mission) {
  document.getElementById("no-active-mission").style.display = "none";
  document.getElementById("active-mission-view").style.display = "block";

  document.getElementById("view-mission-title").textContent = mission.title;
  document.getElementById("view-mission-id").textContent = mission.mission_id;
  document.getElementById("view-mission-repo").textContent = (mission.repository_source?.path || "").split(/[\\/]/).filter(Boolean).pop() || "New project";

  const modeKey = (mission.mode || '').toUpperCase();
  let modeLabel = 'EXISTING REPOSITORY';
  let badgeClass = 'badge-mode-repo';
  if (modeKey.includes('BUILD') || modeKey === 'BUILD_NEW') {
    modeLabel = 'BUILD NEW';
    badgeClass = 'badge-mode-build';
  } else if (modeKey.includes('DEMO')) {
    modeLabel = 'DEMO';
    badgeClass = 'badge-mode-demo';
  } else if (modeKey.includes('SCRATCH')) {
    modeLabel = 'FROM SCRATCH';
    badgeClass = 'badge-mode-scratch';
  }
  const modeBadgeEl = document.getElementById("view-mission-mode-badge");
  if (modeBadgeEl) {
    modeBadgeEl.className = `badge ${badgeClass}`;
    modeBadgeEl.textContent = modeLabel;
    modeBadgeEl.style.display = "inline-flex";
  }

  // Reset criteria list
  const criteriaList = document.getElementById("view-criteria-list");
  criteriaList.innerHTML = (mission.acceptance_criteria || []).map(c => `
    <li style="display: flex; align-items: flex-start; gap: 0.5rem;">
      <span style="color: var(--accent-green); font-weight: 700;">&check;</span>
      <span>${escapeHtml(c)}</span>
    </li>
  `).join("");

  updateExecutionUI(mission);
}

function connectSSE(missionId) {
  if (eventSource) {
    eventSource.close();
    eventSource = null;
  }
  if (pollInterval) {
    clearInterval(pollInterval);
    pollInterval = null;
  }

  eventSource = new EventSource(`/api/v1/missions/${missionId}/stream`);

  eventSource.onmessage = (event) => {
    try {
      const data = JSON.parse(event.data);
      updateExecutionUI(data);

      if (data.status === "completed" || data.status === "failed" || data.status === "cancelled") {
        eventSource.close();
        eventSource = null;
      }
    } catch (err) {
      console.error("SSE parsing error:", err);
    }
  };

  eventSource.onerror = () => {
    if (eventSource) {
      eventSource.close();
      eventSource = null;
    }
    // Fallback to polling every 2s
    pollInterval = setInterval(async () => {
      try {
        const res = await fetch(`/api/v1/missions/${missionId}`);
        if (res.ok) {
          const data = await res.json();
          updateExecutionUI(data);
          if (["completed", "failed", "cancelled"].includes(data.status)) {
            clearInterval(pollInterval);
            pollInterval = null;
          }
        }
      } catch (err) {
        console.error("Polling error:", err);
      }
    }, 2000);
  };
}

function updateExecutionUI(data) {
  const currentState = data.current_state || "PLAN";
  const badge = document.getElementById("view-mission-badge");
  badge.textContent = currentState;
  badge.className = `badge badge-${currentState.toLowerCase()}`;

  document.getElementById("view-mission-elapsed").textContent = `${data.duration_seconds || 0}s`;

  // Update State Machine diagram node highlights
  const MAIN_PATH = ["PLAN", "IMPLEMENT", "TEST", "DEPLOY", "OBSERVE", "VERIFY", "RELEASE"];
  const reached = MAIN_PATH.indexOf(currentState);
  const finished = ["completed", "failed", "cancelled", "interrupted"].includes(data.status);
  ALL_STATES.forEach(st => {
    const node = document.getElementById(`node-${st}`);
    if (node) {
      node.classList.remove("active", "pulse", "visited");
      const idx = MAIN_PATH.indexOf(st);
      if (reached > -1 && idx > -1 && idx < reached) node.classList.add("visited");
      if (st === currentState) node.classList.add("active");
      if (st === currentState && !finished) node.classList.add("pulse");
    }
  });
  const cancelBtn = document.getElementById("btn-cancel-mission");
  if (cancelBtn) cancelBtn.style.display = finished ? "none" : "";

  // Telemetry
  const tel = data.telemetry || {};
  document.getElementById("tel-calls").textContent = tel.llm_call_count ?? 0;
  document.getElementById("tel-tokens").textContent = `${(tel.llm_prompt_tokens ?? 0).toLocaleString()} / ${(tel.llm_completion_tokens ?? 0).toLocaleString()}`;
  document.getElementById("tel-cost").textContent = `$${(tel.llm_estimated_cost_usd ?? 0).toFixed(4)}`;
  document.getElementById("tel-tools").textContent = tel.tool_call_count ?? 0;
  document.getElementById("tel-recovery").textContent = data.recovery_attempts ?? 0;
  document.getElementById("tel-agent").textContent = (data.active_agent || "ORCHESTRATOR").toUpperCase();

  // Latest Action
  const latestActionEl = document.getElementById("view-latest-action");
  if (data.latest_action) {
    latestActionEl.textContent = data.latest_action;
  }

  // Execution Event Timeline
  const timeline = document.getElementById("timeline-container");
  const countEl = document.getElementById("timeline-count");
  if (timeline && data.events) {
    countEl.textContent = `${data.events.length} events`;
    timeline.innerHTML = data.events.map(e => `
      <div class="timeline-item">
        <div class="timeline-dot ${e.to_state ? e.to_state.toLowerCase() : ''}"></div>
        <div class="timeline-content">
          <div class="timeline-meta">
            <span>SEQ #${e.sequence} | ${e.from_state ? e.from_state + ' → ' : ''}<strong>${e.to_state}</strong></span>
            <span>${new Date((e.timestamp || Date.now() / 1000) * 1000).toLocaleTimeString()}</span>
          </div>
          <div style="font-weight: 500; color: var(--text-primary);">${escapeHtml(e.reason || 'State transition executed')}</div>
          ${e.evidence ? `<div style="font-family: var(--font-mono); font-size: 0.75rem; color: var(--accent-cyan); margin-top: 0.25rem; white-space: pre-wrap; max-height: 220px; overflow: auto;">${escapeHtml(formatEvidence(e.evidence.payload || e.evidence))}</div>` : ''}
        </div>
      </div>
    `).join("");
    timeline.scrollTop = timeline.scrollHeight;
  }

  // Git Diff & Repository Changes
  const diffViewer = document.getElementById("diff-viewer");
  const diffCommitInfo = document.getElementById("diff-commit-info");
  if (data.diff) {
    diffViewer.innerHTML = renderDiffLines(data.diff);
    diffCommitInfo.textContent = data.git_state?.terminal_commit ? data.git_state.terminal_commit.slice(0, 10) : "MODIFIED";
  } else {
    diffViewer.innerHTML = `<span style="color: var(--text-muted);">No commit modifications recorded yet.</span>`;
  }

  // 1. Repository Tests
  const tr = data.test_results || {};
  const testBadge = document.getElementById("test-results-badge");
  document.getElementById("test-cmd").textContent = tr.test_command || "pytest tests/";
  document.getElementById("test-passed-cnt").textContent = tr.passed_count ?? 0;
  document.getElementById("test-failed-cnt").textContent = tr.failed_count ?? 0;
  if (tr.passed_count !== undefined) {
    if (tr.failed_count === 0 && tr.passed_count > 0) {
      testBadge.textContent = "PASSED";
      testBadge.className = "badge badge-release";
    } else if (tr.failed_count > 0) {
      testBadge.textContent = "FAILED";
      testBadge.className = "badge badge-failed";
    }
  }

  // 2. NEXUS Criteria Verification
  const ver = data.verification || {};
  const verBadge = document.getElementById("verify-status-badge");
  const verNotes = document.getElementById("verify-notes");
  if (ver.passed === true) {
    verBadge.textContent = "VERIFIED";
    verBadge.className = "badge badge-release";
    verNotes.textContent = ver.notes || "All acceptance criteria verified against evidence.";
  } else if (ver.passed === false) {
    verBadge.textContent = "REJECTED";
    verBadge.className = "badge badge-failed";
    verNotes.textContent = ver.notes || "Criteria verification failed.";
  }

  // 3. Independent Evaluator
  const ev = data.evaluator || {};
  const evBadge = document.getElementById("eval-status-badge");
  const evContainerId = document.getElementById("eval-container-id");
  const evDivergence = document.getElementById("eval-divergence");
  const evText = document.getElementById("eval-result-text");

  evContainerId.textContent = ev.container_id ? ev.container_id.slice(0, 12) : "ephemeral-isolated-evaluator";
  if (ev.divergence_detected) {
    evDivergence.style.display = "block";
  } else {
    evDivergence.style.display = "none";
  }

  if (ev.passed === true) {
    evBadge.textContent = "CERTIFIED PASS";
    evBadge.className = "badge badge-release";
    evText.textContent = `Independent Evaluator passed: ${ev.test_count || 1} tests executed with 0 failures in container isolation.`;
  } else if (ev.passed === false) {
    evBadge.textContent = "EVALUATION FAILED";
    evBadge.className = "badge badge-failed";
    evText.textContent = `Independent Evaluator rejected candidate: ${ev.failure_count || 1} failures encountered.`;
  }

  // Failures & Diagnostics
  const failContainer = document.getElementById("failures-container");
  const failBadge = document.getElementById("failure-count-badge");
  const failures = data.failures || [];
  failBadge.textContent = `${failures.length} Failures`;
  if (failures.length > 0) {
    failContainer.innerHTML = failures.map(f => `
      <div style="padding: 0.5rem; background: rgba(229, 72, 77, 0.1); border-left: 3px solid var(--accent-rose); margin-bottom: 0.5rem; border-radius: var(--radius-sm);">
        <div style="font-weight: 600; color: #f87171;">${f.category} (${f.state_origin})</div>
        <div style="font-size: 0.78rem; color: var(--text-muted);">${escapeHtml(f.root_cause_hypothesis || 'Failure recorded')}</div>
      </div>
    `).join("");
  }
}

function renderDiffLines(diffText) {
  if (!diffText) return "";
  return diffText.split("\n").map(line => {
    let cls = "";
    if (line.startsWith("+") && !line.startsWith("+++")) cls = "diff-line-add";
    else if (line.startsWith("-") && !line.startsWith("---")) cls = "diff-line-del";
    else if (line.startsWith("@@")) cls = "diff-line-hunk";
    return `<div class="${cls}">${escapeHtml(line)}</div>`;
  }).join("");
}

async function handleCancelMission() {
  if (!activeMissionId) return;
  if (!confirm("Are you sure you want to cancel the active mission?")) return;

  try {
    const res = await fetch(`/api/v1/missions/${activeMissionId}/cancel`, { method: "POST" });
    if (res.ok) {
      const data = await res.json();
      updateExecutionUI(data);
    }
  } catch (err) {
    alert(`Cancellation error: ${err.message}`);
  }
}

/* ==============================================================================
   Mission History
   ============================================================================== */
async function loadHistory() {
  const tbody = document.getElementById("history-table-body");
  if (!tbody) return;

  try {
    const res = await fetch("/api/v1/missions");
    if (!res.ok) throw new Error("Failed to load missions");
    const missions = await res.json();

    if (missions.length === 0) {
      tbody.innerHTML = `<tr><td colspan="8" style="text-align: center; color: var(--text-muted); padding: 2rem;">No historical engineering missions recorded yet.</td></tr>`;
      return;
    }

    tbody.innerHTML = missions.map(m => {
      const modeKey = (m.mode || '').toUpperCase();
      let modeLabel = 'EXISTING REPOSITORY';
      let badgeClass = 'badge-mode-repo';
      if (modeKey.includes('BUILD') || modeKey === 'BUILD_NEW') {
        modeLabel = 'BUILD NEW';
        badgeClass = 'badge-mode-build';
      } else if (modeKey.includes('DEMO')) {
        modeLabel = 'DEMO';
        badgeClass = 'badge-mode-demo';
      } else if (modeKey.includes('SCRATCH')) {
        modeLabel = 'FROM SCRATCH';
        badgeClass = 'badge-mode-scratch';
      }

      const repoPath = m.repository_path ? m.repository_path.split(/[\\/]/).pop() : '';

      return `
      <tr>
        <td><code>${m.mission_id}</code></td>
        <td><strong>${escapeHtml(m.title)}</strong></td>
        <td>
          <span class="badge ${badgeClass}">${modeLabel}</span>
          ${repoPath ? `<div style="font-size: 0.72rem; color: var(--text-muted); font-family: var(--font-mono); margin-top: 0.2rem;" title="${escapeHtml(m.repository_path || '')}">${escapeHtml(repoPath)}</div>` : ''}
        </td>
        <td><span class="badge badge-${(m.status || 'created').toLowerCase()}">${m.status}</span></td>
        <td><span class="badge badge-${(m.current_state || 'plan').toLowerCase()}">${m.current_state}</span></td>
        <td>${m.duration_seconds || 0}s</td>
        <td>${m.evaluator_passed ? '<span style="color: #34d399;">PASSED</span>' : (m.evaluator_passed === false ? '<span style="color: #f87171;">FAILED</span>' : 'N/A')}</td>
        <td>
          <button class="btn btn-secondary" style="font-size: 0.75rem; padding: 0.25rem 0.5rem;" onclick="viewHistoricalMission('${m.mission_id}')">Inspect</button>
          <button class="btn btn-secondary" style="font-size: 0.75rem; padding: 0.25rem 0.5rem; margin-left: 0.3rem;" onclick="openArtifactModal('${m.mission_id}')">Artifact</button>
        </td>
      </tr>
      `;
    }).join("");
  } catch (err) {
    tbody.innerHTML = `<tr><td colspan="8" style="color: var(--accent-rose); text-align: center;">Error loading history: ${err.message}</td></tr>`;
  }
}

async function viewHistoricalMission(missionId) {
  try {
    const res = await fetch(`/api/v1/missions/${missionId}`);
    if (!res.ok) throw new Error("Mission not found");
    const mission = await res.json();
    activeMissionId = mission.mission_id;
    switchTab("active");
    setupActiveMissionView(mission);
    connectSSE(mission.mission_id);
  } catch (err) {
    alert(`Error: ${err.message}`);
  }
}

/* ==============================================================================
   Final Engineering Report Modal
   ============================================================================== */
async function openReportModal() {
  if (!activeMissionId) return;
  const modal = document.getElementById("modal-report");
  const content = document.getElementById("report-modal-content");
  modal.style.display = "flex";
  content.innerHTML = `<span style="color: var(--text-muted);">Generating engineering report...</span>`;

  try {
    const res = await fetch(`/api/v1/missions/${activeMissionId}`);
    const m = await res.json();

    const modeKey = (m.mode || '').toUpperCase();
    let modeLabel = 'EXISTING REPOSITORY';
    let badgeClass = 'badge-mode-repo';
    if (modeKey.includes('BUILD') || modeKey === 'BUILD_NEW') {
      modeLabel = 'BUILD NEW';
      badgeClass = 'badge-mode-build';
    } else if (modeKey.includes('DEMO')) {
      modeLabel = 'DEMO';
      badgeClass = 'badge-mode-demo';
    } else if (modeKey.includes('SCRATCH')) {
      modeLabel = 'FROM SCRATCH';
      badgeClass = 'badge-mode-scratch';
    }

    content.innerHTML = `
      <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 1rem; padding-bottom: 0.5rem; border-bottom: 1px solid var(--border-color);">
        <div>
          <div style="display: flex; align-items: center; gap: 0.6rem; margin-bottom: 0.35rem;">
            <h3 style="font-size: 1.15rem; font-weight: 700; color: var(--text-primary);">${escapeHtml(m.title)}</h3>
            <span class="badge ${badgeClass}">${modeLabel}</span>
          </div>
          <div style="font-family: var(--font-mono); font-size: 0.8rem; color: var(--text-muted);">
            Mission ID: ${m.mission_id} | Created: ${new Date(m.created_at * 1000).toLocaleString()}
          </div>
          ${m.repository_source?.path ? `<div style="font-family: var(--font-mono); font-size: 0.75rem; color: var(--text-secondary); margin-top: 0.25rem;">Project: <code>${escapeHtml(m.repository_source.path.split(/[\\/]/).filter(Boolean).pop())}</code></div>` : ''}
        </div>
        <span class="badge badge-${(m.current_state || 'plan').toLowerCase()}">${m.current_state}</span>
      </div>

      ${m.spec_text ? `
      <div style="background: var(--bg-secondary); padding: 0.85rem; border-radius: var(--radius-sm); border: 1px solid var(--border-color); margin-bottom: 1rem;">
        <div style="font-size: 0.75rem; text-transform: uppercase; color: var(--text-muted); font-weight: 600; margin-bottom: 0.35rem;">Requirement Specification</div>
        <div style="font-size: 0.85rem; color: var(--text-primary); white-space: pre-wrap;">${escapeHtml(m.spec_text)}</div>
      </div>
      ` : ''}

      <div style="display: grid; grid-template-columns: 1fr 1fr; gap: 1rem; margin-bottom: 1rem;">
        <div style="background: var(--bg-secondary); padding: 0.85rem; border-radius: var(--radius-sm); border: 1px solid var(--border-color);">
          <div style="font-size: 0.75rem; text-transform: uppercase; color: var(--text-muted); font-weight: 600; margin-bottom: 0.35rem;">Repository State</div>
          <div style="font-size: 0.85rem;"><strong>Starting Commit:</strong> <code>${(m.git_state && m.git_state.starting_commit) ? m.git_state.starting_commit.slice(0, 10) : 'N/A'}</code></div>
          <div style="font-size: 0.85rem;"><strong>Terminal Commit:</strong> <code>${(m.git_state && m.git_state.terminal_commit) ? m.git_state.terminal_commit.slice(0, 10) : 'N/A'}</code></div>
        </div>

        <div style="background: var(--bg-secondary); padding: 0.85rem; border-radius: var(--radius-sm); border: 1px solid var(--border-color);">
          <div style="font-size: 0.75rem; text-transform: uppercase; color: var(--text-muted); font-weight: 600; margin-bottom: 0.35rem;">Execution Metrics</div>
          <div style="font-size: 0.85rem;"><strong>Duration:</strong> ${m.duration_seconds || 0}s | <strong>LLM Calls:</strong> ${m.telemetry?.llm_call_count || 0}</div>
          <div style="font-size: 0.85rem;"><strong>Total Tokens:</strong> ${(m.telemetry?.llm_total_tokens || 0).toLocaleString()} | <strong>Cost:</strong> $${(m.telemetry?.llm_estimated_cost_usd || 0).toFixed(4)}</div>
        </div>
      </div>

      <div style="margin-bottom: 1rem;">
        <h4 style="font-size: 0.9rem; font-weight: 600; margin-bottom: 0.35rem;">Acceptance Criteria Verification</h4>
        <ul style="list-style: none; display: flex; flex-direction: column; gap: 0.35rem; font-size: 0.85rem;">
          ${(m.acceptance_criteria || []).map(c => `<li>${escapeHtml(c)}</li>`).join("")}
        </ul>
      </div>

      <div style="display: grid; grid-template-columns: 1fr 1fr; gap: 1rem; margin-bottom: 1rem;">
        <div style="background: var(--bg-secondary); padding: 0.75rem; border-radius: var(--radius-sm); border: 1px solid var(--border-color); font-size: 0.85rem;">
          <div style="font-size: 0.75rem; text-transform: uppercase; color: var(--text-muted); font-weight: 600; margin-bottom: 0.35rem;">1. Repository Tests (Tester Agent)</div>
          <div>Command: <code>${m.test_results?.test_command || 'pytest'}</code></div>
          <div>Passed: <strong style="color: #34d399;">${m.test_results?.passed_count ?? 0}</strong> | Failed: <strong style="color: #f87171;">${m.test_results?.failed_count ?? 0}</strong></div>
        </div>

        <div style="background: var(--bg-secondary); padding: 0.75rem; border-radius: var(--radius-sm); border: 1px solid var(--border-color); font-size: 0.85rem;">
          <div style="font-size: 0.75rem; text-transform: uppercase; color: var(--text-muted); font-weight: 600; margin-bottom: 0.35rem;">2. NEXUS Verification (Verifier Agent)</div>
          <div>Status: <strong>${m.verification?.passed ? '<span style="color: #34d399;">VERIFIED</span>' : (m.verification?.passed === false ? '<span style="color: #f87171;">FAILED</span>' : 'N/A')}</strong></div>
          <div style="font-size: 0.78rem; color: var(--text-muted); margin-top: 0.25rem;">${escapeHtml(m.verification?.notes || 'Criteria verified against evidence.')}</div>
        </div>
      </div>

      <div style="margin-bottom: 1rem;">
        <h4 style="font-size: 0.9rem; font-weight: 600; margin-bottom: 0.35rem;">3. Independent Evaluator Certification (Isolated Container)</h4>
        <div style="background: var(--bg-secondary); padding: 0.75rem; border-radius: var(--radius-sm); border: 1px solid var(--border-color); font-size: 0.85rem;">
          Status: <strong>${m.evaluator?.passed ? '<span style="color: #34d399;">PASSED</span>' : '<span style="color: #f87171;">FAILED / PENDING</span>'}</strong> | 
          Container: <code>${m.evaluator?.container_id ? m.evaluator.container_id.slice(0, 12) : 'host-evaluator'}</code>
          ${m.evaluator?.divergence_detected ? '<div style="color: #f87171; margin-top: 0.35rem;">Divergence Detected: Agent claimed release but hidden evaluation failed.</div>' : ''}
        </div>
      </div>

      <div>
        <h4 style="font-size: 0.9rem; font-weight: 600; margin-bottom: 0.35rem;">Git Commit Modifications</h4>
        <div class="diff-container" style="max-height: 250px;">
          ${m.diff ? renderDiffLines(m.diff) : '<span style="color: var(--text-muted);">No file modifications detected.</span>'}
        </div>
      </div>
    `;
  } catch (err) {
    content.innerHTML = `<span style="color: var(--accent-rose);">Error generating report: ${err.message}</span>`;
  }
}

function closeReportModal() {
  document.getElementById("modal-report").style.display = "none";
}

function escapeHtml(str) {
  if (!str) return "";
  return String(str)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#039;");
}

/* ==============================================================================
   Artifact Inspector — Generic Project / Workspace Inspection
   ============================================================================== */

let _artifactMissionId = null;
let _artifactWorkspace = null;

async function openArtifactModal(overrideMissionId) {
  const missionId = overrideMissionId || activeMissionId;
  if (!missionId) return;

  _artifactMissionId = missionId;
  _artifactWorkspace = null;

  const modal = document.getElementById("modal-artifact");
  modal.style.display = "flex";

  // Reset state
  _resetArtifactViewer();
  document.getElementById("artifact-tree").innerHTML =
    `<span style="color: var(--text-muted); font-size: 0.8rem;">Loading files...</span>`;
  document.getElementById("artifact-body").style.display = "none";
  document.getElementById("artifact-unavailable").style.display = "none";
  document.getElementById("artifact-meta-bar").textContent = "";

  try {
    // 1. Fetch artifact metadata (workspace identity)
    const metaRes = await fetch(`/api/v1/missions/${missionId}/artifact`);
    if (!metaRes.ok) {
      _showArtifactUnavailable("Could not load artifact metadata.");
      return;
    }
    const meta = await metaRes.json();

    if (!meta.available) {
      _showArtifactUnavailable(meta.reason || "Workspace no longer available.");
      return;
    }

    _artifactWorkspace = meta.workspace_path;

    // Build meta bar
    const modeKey = (meta.mode || "").toUpperCase();
    let modeLabel = "EXISTING REPOSITORY";
    let modeColor = "var(--accent-blue)";
    if (modeKey.includes("BUILD")) { modeLabel = "BUILD NEW"; modeColor = "var(--accent-green)"; }
    else if (modeKey.includes("DEMO")) { modeLabel = "DEMO"; modeColor = "var(--accent-amber)"; }

    document.getElementById("artifact-meta-bar").innerHTML =
      `<span style="background: rgba(15, 23, 42, 0.06); color: ${modeColor}; padding: 0.15rem 0.5rem; border-radius: 4px; font-weight: 600; font-size: 0.72rem; text-transform: uppercase; font-family: var(--font-mono); margin-right: 0.5rem;">${modeLabel}</span>` +
      `<span style="color: var(--text-secondary);">${escapeHtml(meta.project_name || "Project")}</span>` +
      (meta.title ? ` <span style="color: var(--text-muted);">— ${escapeHtml(meta.title)}</span>` : "");

    // 2. Fetch file tree
    const treeRes = await fetch(`/api/v1/missions/${missionId}/artifact/files`);
    if (!treeRes.ok) {
      _showArtifactUnavailable("Could not load file tree.");
      return;
    }
    const treeData = await treeRes.json();

    document.getElementById("artifact-body").style.display = "flex";
    document.getElementById("artifact-tree").innerHTML = "";
    _renderTreeEntries(treeData.tree || [], document.getElementById("artifact-tree"), 0);

  } catch (err) {
    _showArtifactUnavailable(`Error: ${err.message}`);
  }
}

function _showArtifactUnavailable(reason) {
  document.getElementById("artifact-body").style.display = "none";
  document.getElementById("artifact-unavailable").style.display = "block";
  document.getElementById("artifact-unavailable-reason").textContent = reason;
}

function _resetArtifactViewer() {
  document.getElementById("artifact-placeholder").style.display = "flex";
  document.getElementById("artifact-code-view").style.display = "none";
  document.getElementById("artifact-error-view").style.display = "none";
  document.getElementById("artifact-loading").style.display = "none";
  document.getElementById("artifact-file-name").textContent = "";
  document.getElementById("artifact-file-size").textContent = "";
  // Remove selection from tree
  document.querySelectorAll(".artifact-file-entry.selected").forEach(el => el.classList.remove("selected"));
}

function _renderTreeEntries(entries, container, depth) {
  entries.forEach(entry => {
    const el = document.createElement("div");
    el.style.paddingLeft = `${depth * 14}px`;
    el.style.marginBottom = "1px";

    if (entry.type === "directory") {
      // Collapsible folder
      const header = document.createElement("div");
      header.className = "artifact-dir-entry";
      header.style.cssText = "display:flex;align-items:center;gap:0.4rem;cursor:pointer;padding:0.18rem 0.3rem;border-radius:4px;color:var(--text-secondary);user-select:none;";
      header.innerHTML = `
        <span class="artifact-dir-arrow" style="font-size:0.7rem;transition:transform 0.15s;display:inline-block;transform:rotate(90deg);">▶</span>
        <svg width="13" height="13" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24" style="flex-shrink:0;color:var(--accent-amber);opacity:0.8"><path d="M22 19a2 2 0 01-2 2H4a2 2 0 01-2-2V5a2 2 0 012-2h5l2 3h9a2 2 0 012 2z"/></svg>
        <span style="font-size:0.8rem;">${escapeHtml(entry.name)}/</span>`;
      el.appendChild(header);

      const childContainer = document.createElement("div");
      childContainer.className = "artifact-dir-children";
      el.appendChild(childContainer);

      let expanded = true;
      header.addEventListener("click", () => {
        expanded = !expanded;
        childContainer.style.display = expanded ? "block" : "none";
        header.querySelector(".artifact-dir-arrow").style.transform = expanded ? "rotate(90deg)" : "rotate(0deg)";
      });

      if (entry.children && entry.children.length > 0) {
        _renderTreeEntries(entry.children, childContainer, 0);
      } else {
        childContainer.innerHTML = `<div style="padding:0.15rem 0 0.15rem 1.2rem;color:var(--text-muted);font-size:0.75rem;">(empty)</div>`;
      }

    } else {
      // File entry
      const row = document.createElement("div");
      row.className = "artifact-file-entry";
      row.dataset.path = entry.path;
      row.style.cssText = "display:flex;align-items:center;gap:0.35rem;cursor:pointer;padding:0.18rem 0.3rem;border-radius:4px;color:var(--text-primary);";
      const ext = entry.name.includes(".") ? entry.name.split(".").pop().toLowerCase() : "";
      const iconColor = _fileIconColor(ext);
      row.innerHTML = `
        <svg width="12" height="12" fill="currentColor" viewBox="0 0 24 24" style="flex-shrink:0;color:${iconColor};opacity:0.8">
          <path d="M14 2H6a2 2 0 00-2 2v16a2 2 0 002 2h12a2 2 0 002-2V8z"/><polyline points="14 2 14 8 20 8"/>
        </svg>
        <span style="font-size:0.79rem;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${escapeHtml(entry.name)}</span>
        ${entry.size ? `<span style="margin-left:auto;font-size:0.68rem;color:var(--text-muted);flex-shrink:0;">${_fmtSize(entry.size)}</span>` : ""}`;

      row.addEventListener("click", () => {
        // Highlight selection
        document.querySelectorAll(".artifact-file-entry.selected").forEach(e => {
          e.classList.remove("selected");
          e.style.background = "";
        });
        row.classList.add("selected");
        row.style.background = "rgba(255, 107, 53,0.15)";
        _loadFileContent(entry.path, entry.name, entry.size, entry.text);
      });

      // Hover effect
      row.addEventListener("mouseenter", () => { if (!row.classList.contains("selected")) row.style.background = "rgba(15, 23, 42, 0.04)"; });
      row.addEventListener("mouseleave", () => { if (!row.classList.contains("selected")) row.style.background = ""; });

      el.appendChild(row);
    }

    container.appendChild(el);
  });
}

async function _loadFileContent(relativePath, fileName, sizeBytes, isText) {
  if (!_artifactMissionId) return;

  document.getElementById("artifact-placeholder").style.display = "none";
  document.getElementById("artifact-code-view").style.display = "none";
  document.getElementById("artifact-error-view").style.display = "none";
  document.getElementById("artifact-loading").style.display = "block";

  document.getElementById("artifact-file-name").textContent = relativePath;
  document.getElementById("artifact-file-size").textContent = sizeBytes ? `(${_fmtSize(sizeBytes)})` : "";

  if (!isText) {
    document.getElementById("artifact-loading").style.display = "none";
    document.getElementById("artifact-error-view").style.display = "block";
    document.getElementById("artifact-error-view").innerHTML =
      `<svg width="20" height="20" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24" style="display:inline;vertical-align:middle;margin-right:0.4rem;opacity:0.5"><circle cx="12" cy="12" r="10"/><line x1="12" y1="8" x2="12" y2="12"/><line x1="12" y1="16" x2="12.01" y2="16"/></svg>Binary or unsupported file — not previewable.`;
    return;
  }

  try {
    const res = await fetch(`/api/v1/missions/${_artifactMissionId}/artifact/files?path=${encodeURIComponent(relativePath)}`);
    const data = await res.json();
    document.getElementById("artifact-loading").style.display = "none";

    if (data.previewable && data.content !== null) {
      const codeEl = document.getElementById("artifact-code-view");
      codeEl.textContent = data.content;
      codeEl.style.display = "block";
    } else {
      document.getElementById("artifact-error-view").style.display = "block";
      document.getElementById("artifact-error-view").innerHTML =
        `<svg width="20" height="20" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24" style="display:inline;vertical-align:middle;margin-right:0.4rem;opacity:0.5"><circle cx="12" cy="12" r="10"/><line x1="12" y1="8" x2="12" y2="12"/><line x1="12" y1="16" x2="12.01" y2="16"/></svg>` +
        escapeHtml(data.error || "Cannot display this file.");
    }
  } catch (err) {
    document.getElementById("artifact-loading").style.display = "none";
    document.getElementById("artifact-error-view").style.display = "block";
    document.getElementById("artifact-error-view").textContent = `Failed to load file: ${err.message}`;
  }
}

function closeArtifactModal() {
  document.getElementById("modal-artifact").style.display = "none";
  _artifactMissionId = null;
  _artifactWorkspace = null;
}

function _fileIconColor(ext) {
  const map = {
    py: "#e8b04a", js: "#eab308", ts: "#ff6b35", tsx: "#ff6b35", jsx: "#4fb3bf",
    md: "#8e9aaf", json: "#5cc98a", yaml: "#5cc98a", yml: "#5cc98a", toml: "#5cc98a",
    html: "#f97316", css: "#a855f7", sql: "#4fb3bf", sh: "#34d399", go: "#4fb3bf",
    rs: "#f97316", dockerfile: "#2563eb",
  };
  return map[ext] || "var(--text-muted)";
}

function _fmtSize(bytes) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

// Compatibility helper wrappers
function renderMissionView(data) { updateExecutionUI(data); }
function renderTestResults(data) { updateExecutionUI(data); }
function renderVerification(data) { updateExecutionUI(data); }



// Show evidence as readable text: real newlines, one "key: value" per line.
function formatEvidence(ev) {
  const text = typeof ev === "string" ? ev : Object.entries(ev || {})
    .map(([k, v]) => `${k}: ${typeof v === "string" ? v : JSON.stringify(v)}`)
    .join("\n");
  return text.replace(/\n/g, "\n");
}

// Overview stats, computed from real mission records.
async function loadHubStats() {
  try {
    const res = await fetch("/api/v1/missions");
    if (!res.ok) return;
    const data = await res.json();
    const missions = Array.isArray(data) ? data : (data.missions || []);
    const released = missions.filter(m => m.current_state === "RELEASE" && m.status === "completed");
    const times = released.map(m => m.duration_seconds).filter(Boolean).sort((a, b) => a - b);
    const median = times.length ? times[Math.floor(times.length / 2)] : null;
    document.getElementById("hub-stat-total").textContent = missions.length.toLocaleString();
    document.getElementById("hub-stat-released").textContent = released.length.toLocaleString();
    document.getElementById("hub-stat-time").textContent = median ? `${Math.round(median)} s` : "–";
  } catch (_) { /* stats are optional */ }
}
document.addEventListener("DOMContentLoaded", loadHubStats);

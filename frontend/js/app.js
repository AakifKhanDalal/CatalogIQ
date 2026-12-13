let sourceChartInstance = null;
let coverageChartInstance = null;
let cachedMatches = [];

function showAlert(message, type = "success") {
  const box = document.getElementById("alert-box");
  box.innerHTML = `<div class="alert alert-${type} alert-dismissible fade show" role="alert">
    ${message}
    <button type="button" class="btn-close" data-bs-dismiss="alert"></button>
  </div>`;
}

// Navigation Routing
document.querySelectorAll("#nav-tabs .nav-link").forEach((link) => {
  link.addEventListener("click", (e) => {
    e.preventDefault();
    document.querySelectorAll("#nav-tabs .nav-link").forEach((l) => l.classList.remove("active"));
    link.classList.add("active");

    const target = link.dataset.page;
    document.querySelectorAll(".page-section").forEach((sec) => sec.classList.add("d-none"));
    document.getElementById(`page-${target}`).classList.remove("d-none");

    if (target === "dashboard") loadDashboard();
    if (target === "import") loadCatalogDropdowns();
    if (target === "explorer") loadProducts();
    if (target === "suggestions" || target === "review") loadMatches();
    if (target === "master") loadMasterCatalog();
    if (target === "history") loadHistory();
  });
});

// 1. Overview Dashboard
async function loadDashboard() {
  const res = await fetch("/api/analytics/summary");
  const data = await res.json();

  const kpis = [
    { label: "Imported Products", val: data.total_imported_products, color: "primary" },
    { label: "Unique Products", val: data.total_unique_products, color: "dark" },
    { label: "Duplicates Found", val: data.duplicate_product_count, color: "info" },
    { label: "Matched Products", val: data.matched_products, color: "success" },
    { label: "Pending Reviews", val: data.pending_manual_reviews, color: "warning" },
    { label: "Avg Similarity", val: `${data.average_matching_similarity}%`, color: "secondary" },
    { label: "Review Accuracy", val: data.matching_accuracy_percent !== null ? `${data.matching_accuracy_percent}%` : "N/A", color: "success" },
  ];

  document.getElementById("kpi-cards").innerHTML = kpis
    .map(
      (k) => `<div class="col-md-3 col-sm-6">
        <div class="card border-start border-${k.color} border-4 shadow-sm p-3">
          <div class="text-muted small">${k.label}</div>
          <div class="fs-4 fw-bold">${k.val}</div>
        </div>
      </div>`
    )
    .join("");

  const ctx1 = document.getElementById("sourceChart").getContext("2d");
  if (sourceChartInstance) sourceChartInstance.destroy();
  sourceChartInstance = new Chart(ctx1, {
    type: "bar",
    data: {
      labels: data.source_distribution.map((s) => s.catalog),
      datasets: [{ label: "Products", data: data.source_distribution.map((s) => s.count), backgroundColor: "#0dcaf0" }],
    },
  });

  const ctx2 = document.getElementById("coverageChart").getContext("2d");
  if (coverageChartInstance) coverageChartInstance.destroy();
  coverageChartInstance = new Chart(ctx2, {
    type: "doughnut",
    data: {
      labels: ["Matched Products", "Unmatched Products"],
      datasets: [{ data: [data.matched_products, data.unmatched_products], backgroundColor: ["#198754", "#adb5bd"] }],
    },
  });
}

// 2. Catalog Imports
async function loadCatalogDropdowns() {
  const res = await fetch("/api/imports/catalogs");
  const catalogs = await res.json();
  const options = catalogs.map((c) => `<option value="${c.id}">${c.name} (${c.retailer_code})</option>`).join("");
  document.querySelectorAll(".catalog-select").forEach((sel) => (sel.innerHTML = options));
}

document.getElementById("form-create-catalog").addEventListener("submit", async (e) => {
  e.preventDefault();
  const formData = Object.fromEntries(new FormData(e.target));
  const res = await fetch("/api/imports/catalogs", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(formData),
  });
  if (res.ok) {
    showAlert("Retailer catalog registered.");
    e.target.reset();
    loadCatalogDropdowns();
  } else {
    const err = await res.json();
    showAlert(err.detail || "Failed to create catalog", "danger");
  }
});

document.getElementById("form-upload-file").addEventListener("submit", async (e) => {
  e.preventDefault();
  const fd = new FormData(e.target);
  const res = await fetch("/api/imports/upload", { method: "POST", body: fd });
  const data = await res.json();
  if (res.ok) {
    showAlert(`Imported ${data.processed_records}/${data.total_records} products (Job #${data.job_id}).`);
    e.target.reset();
  } else {
    showAlert(data.detail || "Upload error", "danger");
  }
});

document.getElementById("form-manual-product").addEventListener("submit", async (e) => {
  e.preventDefault();
  const raw = Object.fromEntries(new FormData(e.target));
  raw.source_catalog_id = parseInt(raw.source_catalog_id, 10);
  raw.price = raw.price ? parseFloat(raw.price) : null;
  const res = await fetch("/api/imports/manual", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(raw),
  });
  if (res.ok) {
    showAlert("Manual product added and normalized.");
    e.target.reset();
  } else {
    showAlert("Failed to add product", "danger");
  }
});

// 3. Product Explorer
async function loadProducts(search = "") {
  const res = await fetch(`/api/products/?search=${encodeURIComponent(search)}&limit=100`);
  const products = await res.json();
  document.getElementById("explorer-tbody").innerHTML = products
    .map((p) => {
      const specs = Object.entries(p.extracted_specs || {})
        .map(([k, v]) => `<span class="spec-badge">${k}: ${v}</span>`)
        .join("");
      return `<tr>
        <td>${p.id}</td>
        <td><strong>${p.raw_name}</strong><br><small class="text-muted">SKU: ${p.raw_sku || "-"}</small></td>
        <td class="text-primary">${p.norm_name || ""}</td>
        <td>${p.norm_brand || "-"}</td>
        <td><code>${p.norm_sku || "-"}</code></td>
        <td>${specs || "-"}</td>
        <td>${p.price !== null ? `$${p.price.toFixed(2)}` : "-"}</td>
        <td><span class="badge bg-secondary">${p.match_status}</span></td>
      </tr>`;
    })
    .join("");
}

document.getElementById("explorer-search").addEventListener("input", (e) => loadProducts(e.target.value));

// 4. Matching Engine Execution
document.getElementById("form-run-matching").addEventListener("submit", async (e) => {
  e.preventDefault();
  const fd = Object.fromEntries(new FormData(e.target));
  const payload = {
    min_score: parseFloat(fd.min_score || "60"),
    auto_approve_above: fd.auto_approve_above ? parseFloat(fd.auto_approve_above) : null,
  };
  const res = await fetch("/api/matching/run", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const data = await res.json();
  if (res.ok) {
    showAlert(`Matching Job #${data.job_id} complete: evaluated ${data.candidates_evaluated} pairs, found ${data.matches_found} matches.`);
  }
});

// 5, 6 & 7. Suggested Matches, Side-by-Side Comparison & Manual Review
async function loadMatches() {
  const res = await fetch("/api/matching/suggestions?limit=100");
  cachedMatches = await res.json();

  document.getElementById("suggestions-tbody").innerHTML = cachedMatches
    .map(
      (m) => `<tr>
        <td>#${m.id}</td>
        <td>[ID ${m.source_product.id}] ${m.source_product.raw_name}</td>
        <td>[ID ${m.target_product.id}] ${m.target_product.raw_name}</td>
        <td class="fw-bold">${m.overall_score}%</td>
        <td><span class="badge tier-${m.confidence_tier}">${m.confidence_tier}</span></td>
        <td><small>${m.match_method}</small></td>
        <td><span class="badge bg-light text-dark border">${m.status}</span></td>
        <td>
          <button class="btn btn-sm btn-outline-primary" onclick="inspectMatch(${m.id})">Inspect</button>
          <button class="btn btn-sm btn-success" onclick="submitReview(${m.id}, 'APPROVED')">Approve</button>
          <button class="btn btn-sm btn-danger" onclick="submitReview(${m.id}, 'REJECTED')">Reject</button>
        </td>
      </tr>`
    )
    .join("");

  const pending = cachedMatches.filter((m) => m.status === "SUGGESTED");
  document.getElementById("review-queue-cards").innerHTML =
    pending.length === 0
      ? `<p class="text-muted">No pending matches awaiting manual review.</p>`
      : pending
          .map(
            (m) => `<div class="col-md-6">
              <div class="card shadow-sm p-3">
                <div class="d-flex justify-content-between mb-2">
                  <span class="badge tier-${m.confidence_tier}">${m.confidence_tier} (${m.overall_score}%)</span>
                  <small class="text-muted">${m.match_method}</small>
                </div>
                <p class="mb-1"><strong>A:</strong> ${m.source_product.raw_name} (${m.source_product.raw_sku})</p>
                <p class="mb-2"><strong>B:</strong> ${m.target_product.raw_name} (${m.target_product.raw_sku})</p>
                <div class="d-flex gap-2">
                  <button class="btn btn-sm btn-outline-primary" onclick="inspectMatch(${m.id})">Compare Side-by-Side</button>
                  <button class="btn btn-sm btn-success" onclick="submitReview(${m.id}, 'APPROVED')">Approve Merge</button>
                  <button class="btn btn-sm btn-outline-danger" onclick="submitReview(${m.id}, 'REJECTED')">Reject</button>
                </div>
              </div>
            </div>`
          )
          .join("");
}

function inspectMatch(matchId) {
  const m = cachedMatches.find((x) => x.id === matchId);
  if (!m) return;

  document.querySelectorAll("#nav-tabs .nav-link").forEach((l) => l.classList.remove("active"));
  document.querySelector('[data-page="comparison"]').classList.add("active");
  document.querySelectorAll(".page-section").forEach((sec) => sec.classList.add("d-none"));
  document.getElementById("page-comparison").classList.remove("d-none");

  const a = m.source_product;
  const b = m.target_product;
  const exp = m.explanation || {};

  const reasonsList = [
    ...(exp.exact_signals || []),
    ...(exp.fuzzy_signals || []),
    ...(exp.attribute_signals || []),
  ]
    .map((r) => `<li class="text-success">${r}</li>`)
    .join("");

  const conflictList = (exp.conflicts || []).map((c) => `<li class="text-danger fw-semibold">${c}</li>`).join("");

  document.getElementById("comparison-container").innerHTML = `
    <div class="d-flex justify-content-between align-items-center mb-3">
      <h5>Match #${m.id} — Overall Confidence: <span class="text-primary">${m.overall_score}%</span> (${m.confidence_tier})</h5>
      <div>
        <button class="btn btn-success me-1" onclick="submitReview(${m.id}, 'APPROVED')">Approve Match</button>
        <button class="btn btn-danger me-1" onclick="submitReview(${m.id}, 'REJECTED')">Reject Match</button>
        <button class="btn btn-warning" onclick="submitReview(${m.id}, 'SEPARATED')">Separate Merged</button>
      </div>
    </div>
    <table class="table table-bordered">
      <thead class="table-light">
        <tr><th>Field</th><th>Source Product A (ID ${a.id})</th><th>Target Product B (ID ${b.id})</th></tr>
      </thead>
      <tbody>
        <tr><td>Original Name</td><td>${a.raw_name}</td><td>${b.raw_name}</td></tr>
        <tr><td>Normalized Name</td><td><code>${a.norm_name}</code></td><td><code>${b.norm_name}</code></td></tr>
        <tr><td>Brand (Raw / Norm)</td><td>${a.raw_brand || "-"} / <strong>${a.norm_brand || "-"}</strong></td><td>${b.raw_brand || "-"} / <strong>${b.norm_brand || "-"}</strong></td></tr>
        <tr><td>SKU (Raw / Norm)</td><td>${a.raw_sku || "-"} / <code>${a.norm_sku || "-"}</code></td><td>${b.raw_sku || "-"} / <code>${b.norm_sku || "-"}</code></td></tr>
        <tr><td>Global Identifier</td><td>${a.product_identifier || "-"}</td><td>${b.product_identifier || "-"}</td></tr>
        <tr><td>Price</td><td>${a.price !== null ? `$${a.price.toFixed(2)}` : "-"}</td><td>${b.price !== null ? `$${b.price.toFixed(2)}` : "-"}</td></tr>
        <tr><td>Extracted Specs</td><td><code>${JSON.stringify(a.extracted_specs)}</code></td><td><code>${JSON.stringify(b.extracted_specs)}</code></td></tr>
      </tbody>
    </table>
    <div class="row mt-3">
      <div class="col-md-6">
        <h6>Matching Signals (Exact: ${m.exact_score}%, Fuzzy: ${m.fuzzy_score}%, Attr: ${m.attribute_score}%)</h6>
        <ul>${reasonsList || "<li>No positive signals recorded</li>"}</ul>
      </div>
      <div class="col-md-6">
        <h6>Detected Attribute Conflicts</h6>
        <ul>${conflictList || "<li class='text-muted'>No attribute conflicts detected</li>"}</ul>
      </div>
    </div>
  `;
}

async function submitReview(matchId, action) {
  const res = await fetch(`/api/matching/matches/${matchId}/review`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ action, notes: `Actioned via UI: ${action}` }),
  });
  if (res.ok) {
    showAlert(`Match #${matchId} marked as ${action}.`);
    loadMatches();
  }
}

document.getElementById("form-manual-associate").addEventListener("submit", async (e) => {
  e.preventDefault();
  const fd = Object.fromEntries(new FormData(e.target));
  const payload = {
    source_product_id: parseInt(fd.source_product_id, 10),
    target_product_id: parseInt(fd.target_product_id, 10),
    notes: fd.notes,
  };
  const res = await fetch("/api/matching/manual-associate", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (res.ok) {
    showAlert("Products manually linked into Master Catalog.");
    e.target.reset();
  } else {
    const err = await res.json();
    showAlert(err.detail || "Manual link failed", "danger");
  }
});

// 8. Master Catalog
async function loadMasterCatalog() {
  const res = await fetch("/api/master-catalog/");
  const masters = await res.json();
  document.getElementById("master-catalog-list").innerHTML =
    masters.length === 0
      ? `<p class="text-muted">No master products created yet. Approve suggested matches to build your unified catalog.</p>`
      : masters
          .map((m) => {
            const offers = m.linked_products
              .map(
                (p) => `<li class="list-group-item d-flex justify-content-between align-items-center">
                  <span><strong>Catalog #${p.source_catalog_id}:</strong> ${p.raw_name} (SKU: ${p.raw_sku})</span>
                  <span>
                    <strong class="me-2">${p.price !== null ? `$${p.price.toFixed(2)}` : "N/A"}</strong>
                    ${p.source_url ? `<a href="${p.source_url}" target="_blank" class="btn btn-xs btn-outline-secondary py-0 px-2">URL</a>` : ""}
                  </span>
                </li>`
              )
              .join("");

            const spread =
              m.min_price !== null && m.max_price !== null
                ? `$${m.min_price.toFixed(2)} – $${m.max_price.toFixed(2)}`
                : "N/A";

            return `<div class="col-md-6">
              <div class="card shadow-sm p-3 h-100">
                <div class="d-flex justify-content-between">
                  <span class="badge bg-dark">${m.master_sku}</span>
                  <span class="text-success fw-bold">Price Range: ${spread}</span>
                </div>
                <h5 class="mt-2 mb-1">${m.canonical_name}</h5>
                <p class="small text-muted mb-2">Brand: ${m.canonical_brand || "-"} | Category: ${m.category || "-"}</p>
                <ul class="list-group list-group-flush">${offers}</ul>
              </div>
            </div>`;
          })
          .join("");
}

// 9. History
async function loadHistory() {
  const res = await fetch("/api/matching/history");
  const data = await res.json();
  document.querySelector("#history-jobs-table tbody").innerHTML = data.jobs
    .map(
      (j) => `<tr><td>#${j.id}</td><td>${j.status}</td><td>${j.candidates_evaluated}</td><td>${j.matches_found}</td><td>${j.completed_at || "-"}</td></tr>`
    )
    .join("");

  document.querySelector("#history-reviews-table tbody").innerHTML = data.reviews
    .map((r) => `<tr><td>#${r.id}</td><td>#${r.match_id}</td><td><strong>${r.action}</strong></td><td>${r.notes || ""}</td></tr>`)
    .join("");
}

// Initial load
loadDashboard();
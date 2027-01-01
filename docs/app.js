(() => {
  "use strict";

  // ---------------------------------------------------------------------------
  // 0. Persistent Light / Dark Theme Switcher
  // ---------------------------------------------------------------------------
  const themeBtn = document.getElementById("toggle-theme");
  const THEME_STORAGE_KEY = "school-crm-docs-theme";

  function applyTheme(theme) {
    const isDark = theme === "dark";
    document.documentElement.setAttribute("data-theme", isDark ? "dark" : "light");
    if (themeBtn) {
      themeBtn.textContent = isDark ? "☀️ Light" : "🌙 Dark";
      themeBtn.setAttribute("aria-pressed", String(isDark));
    }
  }

  let savedTheme = null;
  try {
    savedTheme = localStorage.getItem(THEME_STORAGE_KEY);
  } catch {
    savedTheme = null;
  }
  const prefersDark =
    typeof window.matchMedia === "function" &&
    window.matchMedia("(prefers-color-scheme: dark)").matches;
  applyTheme(savedTheme || (prefersDark ? "dark" : "light"));

  if (themeBtn) {
    themeBtn.addEventListener("click", () => {
      const current = document.documentElement.getAttribute("data-theme");
      const next = current === "dark" ? "light" : "dark";
      applyTheme(next);
      try {
        localStorage.setItem(THEME_STORAGE_KEY, next);
      } catch {
        // Ignore storage restrictions in private/file:// contexts
      }
    });
  }

  // ---------------------------------------------------------------------------
  // 1. Navigation & Presentation (Slide Deck) Mode
  // ---------------------------------------------------------------------------
  const sections = Array.from(document.querySelectorAll(".slide-section"));
  const navPills = Array.from(document.querySelectorAll(".nav-pill"));
  const toggleBtn = document.getElementById("toggle-presentation");
  const prevBtn = document.getElementById("prev-slide");
  const nextBtn = document.getElementById("next-slide");
  const deckCounter = document.getElementById("deck-counter");
  const deckDots = document.getElementById("deck-dots");

  let activeSlide = 0;
  let presentationMode = false;

  sections.forEach((_, idx) => {
    const dot = document.createElement("button");
    dot.className = "deck-dot" + (idx === 0 ? " active" : "");
    dot.type = "button";
    dot.setAttribute("aria-label", `Go to slide ${idx + 1}`);
    dot.addEventListener("click", () => goToSlide(idx));
    deckDots.appendChild(dot);
  });

  function updateSlideUI() {
    sections.forEach((sec, idx) => sec.classList.toggle("active-slide", idx === activeSlide));
    navPills.forEach((pill, idx) => pill.classList.toggle("active", idx === activeSlide));
    Array.from(deckDots.children).forEach((dot, idx) => dot.classList.toggle("active", idx === activeSlide));
    deckCounter.textContent = `Slide ${activeSlide + 1} of ${sections.length} · Use ← / → keys to navigate`;
    toggleBtn.textContent = presentationMode ? "Exit Present Mode" : "Present Mode";
  }

  function goToSlide(idx) {
    activeSlide = Math.max(0, Math.min(sections.length - 1, idx));
    updateSlideUI();
    if (!presentationMode) {
      sections[activeSlide].scrollIntoView({ behavior: "smooth", block: "start" });
    } else {
      window.scrollTo({ top: 0, behavior: "smooth" });
    }
  }

  navPills.forEach((pill) => {
    pill.addEventListener("click", () => goToSlide(Number(pill.dataset.slide)));
  });

  toggleBtn.addEventListener("click", () => {
    presentationMode = !presentationMode;
    document.body.classList.toggle("presentation-mode", presentationMode);
    updateSlideUI();
    window.scrollTo({ top: 0, behavior: "smooth" });
  });

  prevBtn.addEventListener("click", () => goToSlide(activeSlide - 1));
  nextBtn.addEventListener("click", () => goToSlide(activeSlide + 1));

  document.addEventListener("keydown", (e) => {
    if (!presentationMode) return;
    if (["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement.tagName)) return;
    if (e.key === "ArrowRight" || e.key === "PageDown") {
      e.preventDefault();
      goToSlide(activeSlide + 1);
    } else if (e.key === "ArrowLeft" || e.key === "PageUp") {
      e.preventDefault();
      goToSlide(activeSlide - 1);
    } else if (e.key === "Escape") {
      presentationMode = false;
      document.body.classList.remove("presentation-mode");
      updateSlideUI();
    }
  });

  // ---------------------------------------------------------------------------
  // 2. Interactive Request Flow Diagram & Trace (Slide 1)
  // ---------------------------------------------------------------------------
  const FLOW_CAPTIONS = [
    "Staff open the CRM URL from any browser or phone and sign in with their school Google Workspace account.",
    "Google's Direct IAP checks membership in your CRM Google Groups at the edge—blocking outsiders before the app even wakes up.",
    "Cloud Run verifies the signed Google login token and reads the user's current role straight from Google Workspace Groups.",
    "The app queries Cloud SQL over a private internal VPC link—the database has no public IP and is unreachable from the internet.",
    "Bank accounts stay masked on screen by default; clicking Reveal IBAN requires Admin or Treasurer and writes a permanent audit log entry."
  ];

  const flowNodes = Array.from(document.querySelectorAll(".flow-node"));
  const flowEdges = Array.from(document.querySelectorAll(".flow-edge"));
  const flowCaptionBadge = document.getElementById("flow-caption-badge");
  const flowCaptionText = document.getElementById("flow-caption-text");
  const traceBtn = document.getElementById("trace-request-btn");
  let flowTimer = null;

  function highlightFlow(idx) {
    flowNodes.forEach((el, i) => el.classList.toggle("lit", i <= idx));
    flowEdges.forEach((el) => {
      const edgeIdx = Number(el.dataset.edge);
      el.classList.toggle("lit", edgeIdx <= idx);
    });
    if (flowCaptionBadge) flowCaptionBadge.textContent = `Step ${idx + 1} of ${flowNodes.length}`;
    if (flowCaptionText) flowCaptionText.textContent = FLOW_CAPTIONS[idx] || "";
  }

  flowNodes.forEach((node) => {
    const activate = () => {
      if (flowTimer) {
        clearInterval(flowTimer);
        flowTimer = null;
        traceBtn.textContent = "Trace Request →";
      }
      highlightFlow(Number(node.dataset.step));
    };
    node.addEventListener("click", activate);
    node.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        activate();
      }
    });
  });

  traceBtn.addEventListener("click", () => {
    if (flowTimer) clearInterval(flowTimer);
    let step = 0;
    highlightFlow(0);
    traceBtn.textContent = "Tracing...";
    flowTimer = setInterval(() => {
      step += 1;
      if (step >= flowNodes.length) {
        clearInterval(flowTimer);
        flowTimer = null;
        traceBtn.textContent = "Replay Trace ↻";
        return;
      }
      highlightFlow(step);
    }, 600);
  });

  highlightFlow(0);

  // ---------------------------------------------------------------------------
  // 3. Interactive Architecture Explorer (Slide 2)
  //    Human-first summary + collapsible Under-the-Hood technical details
  // ---------------------------------------------------------------------------
  const ARCH_DATA = {
    users: {
      title: "School Staff (Internet Entry Point)",
      stack: "Public Internet",
      cost: "HTTPS Only",
      desc: "Staff open the CRM URL from any laptop or phone browser. Every request goes over encrypted HTTPS straight to Google's Direct IAP security gate.",
      points: [
        "No VPN client or special software needed—just a browser and school Google login.",
        "Anyone outside your Google Workspace domain is blocked at Google's edge before reaching the app.",
        "The database is never reachable from the internet—only the app can talk to it privately."
      ],
      files: "app/config/settings.py (HSTS, Secure Cookies, CSP)",
      security: "TLS 1.3 HTTPS enforced · HSTS 1 year · Zero public DB access",
      techNote: "Login path: Browser -> HTTPS -> Cloud Run Direct IAP (OAuth2/OIDC) -> Cloud Run (Django verifies ES256 JWT) -> Direct VPC Egress -> Private Cloud SQL."
    },
    iap: {
      title: "Identity-Aware Proxy (Direct IAP)",
      stack: "On-Demand",
      cost: "€0 / month",
      desc: "Acts as the school's front door. Only members of your 4 CRM Google Groups (plus Break-Glass Admin) can get past Google's edge—outsiders never reach the app.",
      points: [
        "No extra Load Balancer needed—saves ~€20/month.",
        "Add or remove people in Google Workspace Groups and access updates automatically."
      ],
      files: "infra/runtime/cloud_run.tf · infra/runtime/iam.tf",
      security: "iap_enabled = true · 4 Role Groups + Break-Glass Admin · Signed ES256 JWT",
      techNote: "Only service-<project_number>@gcp-sa-iap.iam.gserviceaccount.com can invoke Cloud Run; roles/iap.httpsResourceAccessor binds the 4 Google Groups + break-glass admin."
    },
    cloudrun: {
      title: "Cloud Run (Web Application)",
      stack: "On-Demand",
      cost: "€0 / month (idle)",
      desc: "Runs the single-container Django CRM on demand, syncs user roles live from Google Groups, and scales down to zero when idle.",
      points: [
        "Zero virtual machines to update, patch, or keep running overnight.",
        "Google Groups are the single source of truth—roles are locked read-only in Django Admin."
      ],
      files: "infra/runtime/cloud_run.tf · app/accounts/google_groups.py · app/Dockerfile",
      security: "Non-root container · ES256 JWK check · Cloud Identity Groups API v1 · Strict CSP",
      techNote: "Verifies X-Goog-IAP-JWT-Assertion (PyJWT + google-auth), resolves nested Google Groups via keyless ADC (Groups Reader) with 60s TTL cache, fails closed (403/503) with break-glass fallback."
    },
    vpc: {
      title: "Private VPC Network",
      stack: "Always-On",
      cost: "€0 / month",
      desc: "A private internal highway connecting the web app directly to the database so traffic never touches the public internet.",
      points: [
        "Keeps the database completely unreachable from outside Google Cloud.",
        "No gateway VMs or NAT charges."
      ],
      files: "infra/base/network.tf · infra/runtime/cloud_run.tf",
      security: "Direct VPC Egress (PRIVATE_RANGES_ONLY) · Private Services Access",
      techNote: "Routes RFC 1918 traffic through a regional /24 subnet peered with Cloud SQL, avoiding Serverless VPC Access Connector e2-micro VMs."
    },
    sql: {
      title: "Cloud SQL (PostgreSQL)",
      stack: "On-Demand",
      cost: "€0 parked · ~€1.70 paused",
      desc: "Stores families, students, activities, invoices, and encrypted bank mandates—completely hidden from the public internet.",
      points: [
        "Pause with 1 click to keep your data (~€1.70/mo) or destroy to pay €0.",
        "Bank numbers are already encrypted before they ever reach the database."
      ],
      files: "infra/runtime/database.tf",
      security: "ipv4_enabled = false · ssl_mode = ENCRYPTED_ONLY · Daily backups",
      techNote: "Uses PostgreSQL 16 (db-f1-micro) with a random_id name suffix so repeated demo-down/demo-up cycles avoid GCP's 7-day instance name lock."
    },
    jobs: {
      title: "Cloud Run Jobs (Setup & Seed)",
      stack: "On-Demand",
      cost: "€0 / month",
      desc: "Short-lived tasks that automatically prepare database tables and load realistic fake school data whenever a demo spins up.",
      points: [
        "Runs once and shuts off immediately—no admin SSH server needed.",
        "Safe to re-run anytime without creating duplicate records."
      ],
      files: "infra/runtime/cloud_run.tf · seed_demo_data.py",
      security: "Zero bastion host · Runs inside private VPC with runtime SA",
      techNote: "Executes python manage.py migrate --noinput and seed_demo_data (15 synthetic families, 21 students, 6 activities, valid MOD-97 IBANs, 30 EUR invoices)."
    },
    secrets: {
      title: "Secret Manager (Keys Vault)",
      stack: "Always-On",
      cost: "~€0.18 / month",
      desc: "Safely holds the app's encryption keys and database password outside the source code—even when the demo is turned off.",
      points: [
        "No passwords or keys are ever stored in GitHub.",
        "Supports seamless encryption key rotation without downtime."
      ],
      files: "infra/base/secrets.tf · infra/base/iam.tf",
      security: "Per-secret secretAccessor IAM · Secret refs in Cloud Run",
      techNote: "Stores DJANGO_SECRET_KEY, DB_PASSWORD, and MultiFernet FIELD_ENCRYPTION_KEY in infra/base so keys survive infra/runtime teardown."
    },
    registry: {
      title: "Artifact Registry",
      stack: "Always-On",
      cost: "€0 / month",
      desc: "Stores the ready-to-run app image inside Google Cloud so spinning up a demo doesn't have to rebuild from scratch.",
      points: [
        "Automatically cleans up old versions to stay inside the free tier.",
        "Lives in the same region as Cloud Run for fast startup."
      ],
      files: "infra/base/registry.tf",
      security: "Regional Docker repo · Cleanup keeps latest 5 images",
      techNote: "europe-southwest1 Docker repository with 7-day untagged prune policy staying well under the 0.5 GB/month free tier."
    },
    cloudbuild: {
      title: "Google Cloud Build",
      stack: "Always-On",
      cost: "€0 / month",
      desc: "Provides 5 one-click buttons in Google Cloud Console to test/build updates, spin up demos, pause SQL, or shut everything down.",
      points: [
        "Runs automated security tests before publishing any new version.",
        "Every button press is logged in Google Cloud's audit history."
      ],
      files: "infra/base/cloud_build.tf · pipelines/cloudbuild-*.yaml",
      security: "Zero secrets · Scoped build-only & deployer SAs",
      techNote: "2nd-gen GitHub triggers: build-app runs under least-privilege school-crm-builder (no secret or state access); manual lifecycle triggers use school-crm-deployer."
    },
    github: {
      title: "GitHub Repository",
      stack: "Git Hosting",
      cost: "€0 / month",
      desc: "Holds all application code, OpenTofu infrastructure definitions, OpenSpec specs, and GitHub Pages documentation with zero tracked secrets.",
      points: [
        "Connected directly to Google Cloud Build and GitHub Pages at €0/month.",
        "Avoids deprecated Cloud Source Repositories and costly enterprise Git hosts."
      ],
      files: "infra/base/cloud_build.tf · .github/workflows/pages.yml · .gitignore",
      security: "Zero secrets tracked · Protected main branch · Synthetic data only",
      techNote: "Linked via Cloud Build 2nd-gen GitHub App connection; .env, *.tfvars, and *.tfstate are strictly excluded."
    },
    iam: {
      title: "Cloud IAM",
      stack: "Always-On",
      cost: "€0 / month",
      desc: "Gives each cloud service only the exact permissions it needs—separating the running app from the deployment pipelines.",
      points: [
        "The live app cannot alter infrastructure or read unrelated secrets.",
        "Never uses Google's overly broad default service account."
      ],
      files: "infra/base/iam.tf",
      security: "Dedicated runtime, builder & deployer SAs · Per-secret bindings",
      techNote: "school-crm-runtime gets per-secret secretAccessor + cloudsql.client; school-crm-builder builds images only; school-crm-deployer manages runtime apply/destroy."
    }
  };

  const archNodes = Array.from(document.querySelectorAll(".arch-node"));
  const techDrawer = document.getElementById("insp-tech-drawer");

  function selectArchNode(key) {
    const info = ARCH_DATA[key];
    if (!info) return;
    archNodes.forEach((n) => n.classList.toggle("selected", n.dataset.node === key));
    document.getElementById("insp-stack").textContent = info.stack;
    document.getElementById("insp-cost").textContent = info.cost;
    document.getElementById("insp-title").textContent = info.title;
    document.getElementById("insp-desc").textContent = info.desc;
    document.getElementById("insp-files").textContent = info.files;
    document.getElementById("insp-sec").textContent = info.security;
    document.getElementById("insp-tech-note").textContent = info.techNote;
    document.getElementById("insp-points").innerHTML = info.points.map((pt) => `<li>${pt}</li>`).join("");
    if (techDrawer) techDrawer.open = false;
  }

  archNodes.forEach((node) => {
    node.addEventListener("click", () => selectArchNode(node.dataset.node));
    node.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        selectArchNode(node.dataset.node);
      }
    });
  });
  selectArchNode("users");

  // ---------------------------------------------------------------------------
  // 4. Interactive RBAC & IBAN Reveal Simulator (Slide 3)
  // ---------------------------------------------------------------------------
  const ROLES = {
    Admin: {
      email: "admin@colegio-demo.es",
      summary: "Group crm-admins — Full access to families, billing, audited bank reveals, audit history, and Admin panel.",
      canReveal: true,
      perms: [
        ["View Dashboard & Search", true],
        ["Edit Families & Students", true],
        ["Manage Invoices & Payments", true],
        ["Reveal Bank IBAN (Audited)", true],
        ["View Audit History", true],
        ["Admin Panel", true]
      ]
    },
    Treasurer: {
      email: "tesoreria@colegio-demo.es",
      summary: "Group crm-treasurers — Handles monthly invoices, payments, CSV imports, and audited bank reveals (no Admin panel).",
      canReveal: true,
      perms: [
        ["View Dashboard & Search", true],
        ["Edit Families & Students", false],
        ["Manage Invoices & Payments", true],
        ["Reveal Bank IBAN (Audited)", true],
        ["View Audit History", true],
        ["Admin Panel", false]
      ]
    },
    Coordinator: {
      email: "coordinacion@colegio-demo.es",
      summary: "Group crm-coordinators — Manages families, students, and extra-activities (cannot reveal bank accounts or edit billing).",
      canReveal: false,
      perms: [
        ["View Dashboard & Search", true],
        ["Edit Families & Students", true],
        ["Manage Invoices & Payments", false],
        ["Reveal Bank IBAN (Audited)", false],
        ["View Audit History", false],
        ["Admin Panel", false]
      ]
    },
    Viewer: {
      email: "lectura@colegio-demo.es",
      summary: "Group crm-viewers — Read-only access with all bank accounts masked. Removing a user from all 4 groups blocks login (403).",
      canReveal: false,
      perms: [
        ["View Dashboard & Search", true],
        ["Edit Families & Students", false],
        ["Manage Invoices & Payments", false],
        ["Reveal Bank IBAN (Audited)", false],
        ["View Audit History", false],
        ["Admin Panel", false]
      ]
    }
  };

  let currentRole = "Admin";
  const auditEntries = [
    {
      time: "09:14",
      action: "INVOICE_BATCH_GENERATED",
      badge: "badge-slate",
      actor: "tesoreria@colegio-demo.es",
      role: "Treasurer",
      details: "Generated 15 monthly EUR invoices"
    },
    {
      time: "09:18",
      action: "CSV_IMPORT",
      badge: "badge-slate",
      actor: "admin@colegio-demo.es",
      role: "Admin",
      details: "Imported 2 families with encrypted IBANs"
    }
  ];

  const roleBtns = Array.from(document.querySelectorAll(".role-btn"));
  const ibanBox = document.getElementById("sim-iban-box");
  const ibanLabel = document.getElementById("sim-iban-label");
  const ibanValue = document.getElementById("sim-iban-value");
  const ibanStatus = document.getElementById("sim-iban-status");
  const revealBtn = document.getElementById("sim-reveal-btn");
  const hideBtn = document.getElementById("sim-hide-btn");
  const auditBody = document.getElementById("sim-audit-body");
  const auditCount = document.getElementById("audit-count");

  function resetIbanBox() {
    ibanBox.classList.remove("revealed", "denied");
    ibanLabel.textContent = "Masked by Default";
    ibanValue.textContent = "ES** **** **** **** **** 1001";
    ibanStatus.textContent = "Click Reveal IBAN to test how this role is handled.";
    revealBtn.style.display = "inline-flex";
    hideBtn.style.display = "none";
  }

  function renderAudit() {
    auditCount.textContent = `${auditEntries.length} events`;
    auditBody.innerHTML = auditEntries
      .slice(0, 7)
      .map(
        (e) => `
      <tr>
        <td style="font-family:var(--font-mono); white-space:nowrap;">${e.time}</td>
        <td><span class="badge ${e.badge}">${e.action}</span></td>
        <td><strong>${e.actor}</strong> <span style="color:var(--text-muted);">(${e.role})</span></td>
        <td style="color:var(--text-muted);">${e.details}</td>
      </tr>`
      )
      .join("");
  }

  function selectRole(roleName) {
    currentRole = roleName;
    const cfg = ROLES[roleName];
    roleBtns.forEach((b) => b.classList.toggle("active", b.dataset.role === roleName));
    document.getElementById("role-summary").textContent = `${cfg.email} — ${cfg.summary}`;
    document.getElementById("perm-grid").innerHTML = cfg.perms
      .map(
        ([label, ok]) => `
      <div class="perm-item">
        <span>${label}</span>
        <span class="badge ${ok ? "badge-green" : "badge-rose"}">${ok ? "Allowed" : "Blocked"}</span>
      </div>`
      )
      .join("");
    resetIbanBox();
  }

  roleBtns.forEach((b) => b.addEventListener("click", () => selectRole(b.dataset.role)));

  revealBtn.addEventListener("click", () => {
    const cfg = ROLES[currentRole];
    const now = new Date().toISOString().slice(11, 16);
    if (cfg.canReveal) {
      ibanBox.classList.remove("denied");
      ibanBox.classList.add("revealed");
      ibanLabel.textContent = "Revealed (Not Cached · Audited)";
      ibanValue.textContent = "ES15 9999 0000 0000 0000 1001";
      ibanStatus.textContent = `Allowed for ${currentRole}. This view was permanently logged below.`;
      revealBtn.style.display = "none";
      hideBtn.style.display = "inline-flex";
      auditEntries.unshift({
        time: now,
        action: "IBAN_REVEALED",
        badge: "badge-amber",
        actor: cfg.email,
        role: currentRole,
        details: "Viewed masked mandate ES**...1001"
      });
    } else {
      ibanBox.classList.remove("revealed");
      ibanBox.classList.add("denied");
      ibanLabel.textContent = "Access Denied (403)";
      ibanValue.textContent = "ES** **** **** **** **** 1001";
      ibanStatus.textContent = `Blocked: ${currentRole} cannot view bank accounts. Attempt logged below.`;
      auditEntries.unshift({
        time: now,
        action: "UNAUTHORIZED_ACCESS_ATTEMPT",
        badge: "badge-rose",
        actor: cfg.email,
        role: currentRole,
        details: "Blocked attempt to reveal IBAN (requires Admin or Treasurer)"
      });
    }
    renderAudit();
  });

  hideBtn.addEventListener("click", resetIbanBox);

  selectRole("Admin");
  renderAudit();

  // ---------------------------------------------------------------------------
  // 5. Interactive FinOps Monthly Cost Simulator (Slide 4)
  // ---------------------------------------------------------------------------
  const modeCards = Array.from(document.querySelectorAll(".mode-card"));
  const hoursInput = document.getElementById("demo-hours");
  const hoursLabel = document.getElementById("demo-hours-label");
  const hoursWrap = document.getElementById("hours-slider-wrap");

  let finopsMode = "parked";
  const SECRET_MGR_MONTHLY = 0.18;
  const SQL_CPU_HOURLY = 0.013;
  const SQL_DISK_MONTHLY = 1.70;

  function updateFinops() {
    const hours = finopsMode === "always" ? 730 : Number(hoursInput.value);
    hoursWrap.style.opacity = finopsMode === "always" ? "0.45" : "1";
    hoursInput.disabled = finopsMode === "always";
    hoursLabel.textContent = finopsMode === "always" ? "730 hours / month (24/7)" : `${hours} hours / month`;

    const sqlCpu = hours * SQL_CPU_HOURLY;
    const sqlDisk = finopsMode === "parked" ? (hours / 730) * SQL_DISK_MONTHLY : SQL_DISK_MONTHLY;
    const total = SECRET_MGR_MONTHLY + sqlCpu + sqlDisk;

    document.getElementById("cost-sql-disk").textContent = `€${sqlDisk.toFixed(2)}`;
    document.getElementById("cost-sql-cpu").textContent = `€${sqlCpu.toFixed(2)}`;
    document.getElementById("finops-total").textContent = `€${total.toFixed(2)}`;

    const badge = document.getElementById("finops-status-badge");
    const fill = document.getElementById("budget-meter-fill");
    const pct = Math.min(100, Math.max(3, (total / 12) * 100));
    fill.style.width = `${pct}%`;

    if (total <= 5.0) {
      badge.className = "badge badge-green";
      badge.textContent = "Under €5/month target ✓";
      fill.style.backgroundColor = "var(--emerald)";
    } else {
      badge.className = "badge badge-amber";
      badge.textContent = "Above €5/month — pause or park after demos";
      fill.style.backgroundColor = "var(--amber)";
    }
  }

  modeCards.forEach((card) => {
    card.addEventListener("click", () => {
      finopsMode = card.dataset.mode;
      modeCards.forEach((c) => c.classList.toggle("active", c.dataset.mode === finopsMode));
      updateFinops();
    });
  });

  hoursInput.addEventListener("input", updateFinops);
  updateFinops();

  // ---------------------------------------------------------------------------
  // 6. Operator Manual Tabs & Copy Buttons (Slide 5)
  // ---------------------------------------------------------------------------
  const manualTabs = Array.from(document.querySelectorAll(".manual-tab"));
  const manualPanels = Array.from(document.querySelectorAll(".manual-panel"));

  manualTabs.forEach((tab) => {
    tab.addEventListener("click", () => {
      const target = tab.dataset.tab;
      manualTabs.forEach((t) => t.classList.toggle("active", t.dataset.tab === target));
      manualPanels.forEach((p) => p.classList.toggle("active", p.id === `panel-${target}`));
    });
  });

  document.querySelectorAll(".copy-btn").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const pre = btn.parentElement.querySelector("pre");
      if (!pre) return;
      try {
        await navigator.clipboard.writeText(pre.textContent.trim());
        btn.textContent = "Copied ✓";
        setTimeout(() => {
          btn.textContent = "Copy";
        }, 1600);
      } catch {
        btn.textContent = "Select & Copy";
      }
    });
  });
})();

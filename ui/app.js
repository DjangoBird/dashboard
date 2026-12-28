(() => {
  const SVG_NS = "http://www.w3.org/2000/svg";
  const RING_SEGMENTS = 36;
  const $ = (id) => document.getElementById(id);

  let inFlight = false;
  let lastSnapshot = null;

  function buildRing(svgEl) {
    svgEl.textContent = "";
    const cx = 70, cy = 70, r = 56;
    const step = 360 / RING_SEGMENTS;
    const gap = 3.2;
    const segs = [];
    for (let i = 0; i < RING_SEGMENTS; i++) {
      const a0 = (-90 + i * step + gap / 2) * (Math.PI / 180);
      const a1 = (-90 + (i + 1) * step - gap / 2) * (Math.PI / 180);
      const x0 = cx + r * Math.cos(a0), y0 = cy + r * Math.sin(a0);
      const x1 = cx + r * Math.cos(a1), y1 = cy + r * Math.sin(a1);
      const path = document.createElementNS(SVG_NS, "path");
      path.setAttribute("d", `M ${x0.toFixed(2)} ${y0.toFixed(2)} A ${r} ${r} 0 0 1 ${x1.toFixed(2)} ${y1.toFixed(2)}`);
      path.setAttribute("fill", "none");
      path.setAttribute("stroke", "#202530");
      path.setAttribute("stroke-width", "9");
      svgEl.appendChild(path);
      segs.push(path);
    }
    return segs;
  }

  function updateRing(segs, percent, alertThreshold = 90) {
    const pct = Math.max(0, Math.min(100, Number(percent) || 0));
    const lit = Math.round((pct / 100) * segs.length);
    const color = pct >= alertThreshold ? "#E05A4F" : "#E6B86A";
    for (let i = 0; i < segs.length; i++) {
      segs[i].setAttribute("stroke", i < lit ? color : "#202530");
    }
  }

  function ensureLedBar(el, count) {
    const n = count || Number(el.dataset.cells) || 20;
    if (el.childElementCount === n) return;
    el.textContent = "";
    for (let i = 0; i < n; i++) {
      const cell = document.createElement("span");
      cell.className = "led-cell";
      el.appendChild(cell);
    }
  }

  function updateLedBar(el, percent, mode = "accent", count = null) {
    ensureLedBar(el, count);
    const cells = el.children;
    const pct = Math.max(0, Math.min(100, Number(percent) || 0));
    const lit = Math.round((pct / 100) * cells.length);
    const cls = mode === "alert" ? "on-alert" : mode === "white" ? "on" : "on-accent";
    for (let i = 0; i < cells.length; i++) {
      cells[i].className = i < lit ? `led-cell ${cls}` : "led-cell";
    }
  }

  function formatUptime(sec) {
    const s = Math.max(0, Math.floor(Number(sec) || 0));
    const d = Math.floor(s / 86400);
    const h = Math.floor((s % 86400) / 3600);
    const m = Math.floor((s % 3600) / 60);
    return d > 0 ? `${d}d ${h}h ${m}m` : `${h}h ${m}m`;
  }

  function formatSpeed(bps) {
    const v = Math.max(0, Number(bps) || 0);
    if (v >= 1024 ** 3) return `${(v / 1024 ** 3).toFixed(2)} GB/s`;
    if (v >= 1024 ** 2) return `${(v / 1024 ** 2).toFixed(1)} MB/s`;
    if (v >= 1024) return `${(v / 1024).toFixed(1)} KB/s`;
    return `${Math.round(v)} B/s`;
  }

  function formatCountdown(iso) {
    if (!iso) return "";
    const diffMs = Date.parse(iso) - Date.now();
    if (Number.isNaN(diffMs)) return "";
    if (diffMs <= 0) return "now";
    const totalMin = Math.ceil(diffMs / 60000);
    const d = Math.floor(totalMin / 1440);
    const h = Math.floor((totalMin % 1440) / 60);
    const m = totalMin % 60;
    if (d > 0) return `${d}d ${h}h`;
    if (h > 0) return `${h}h ${m}m`;
    return `${m}m`;
  }

  function applyTemp(el, tempC) {
    el.classList.remove("warn", "danger");
    if (tempC == null) {
      el.textContent = "--";
      return;
    }
    el.textContent = `${Math.round(tempC)}°C`;
    if (tempC >= 85) el.classList.add("danger");
    else if (tempC >= 75) el.classList.add("warn");
  }

  function renderSparkline(history) {
    const poly = $("cpu-spark");
    if (!Array.isArray(history) || history.length === 0) {
      poly.setAttribute("points", "");
      return;
    }
    const w = 240, h = 28, pad = 2;
    const n = history.length;
    const pts = history.map((val, idx) => {
      const x = n === 1 ? w : (idx / (n - 1)) * w;
      const pct = Math.max(0, Math.min(100, Number(val) || 0));
      const y = h - pad - (pct / 100) * (h - pad * 2);
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    });
    poly.setAttribute("points", pts.join(" "));
  }

  function renderStorage(disks) {
    const list = $("storage-list");
    list.textContent = "";
    for (const d of (disks || [])) {
      const row = document.createElement("div");
      row.className = "storage-item";

      const name = document.createElement("span");
      name.className = "storage-name v";
      name.textContent = `${d.label} (${d.mount})`;
      name.title = d.mount;

      const bar = document.createElement("div");
      bar.className = "led-bar";
      const mode = d.percent >= 90 ? "alert" : d.percent >= 80 ? "accent" : "white";
      updateLedBar(bar, d.percent, mode, 28);

      const pct = document.createElement("span");
      pct.className = "v";
      pct.style.textAlign = "right";
      pct.textContent = `${Math.round(d.percent)}%`;
      if (d.percent >= 90) pct.classList.add("danger");
      else if (d.percent >= 80) pct.classList.add("warn");

      const cap = document.createElement("span");
      cap.className = "muted";
      cap.style.textAlign = "right";
      cap.textContent = `${d.free_gib.toFixed(0)}G / ${d.total_gib.toFixed(0)}G`;

      row.append(name, bar, pct, cap);
      list.appendChild(row);
    }
  }

  function renderQuotas(quotas) {
    const container = $("quota-providers");
    const meta = $("quota-meta");
    container.textContent = "";

    if (!Array.isArray(quotas) || quotas.length === 0) {
      meta.textContent = "NO PROVIDERS";
      const empty = document.createElement("div");
      empty.className = "quota-error";
      empty.textContent = "OFFLINE / NOT CONFIGURED";
      container.appendChild(empty);
      return;
    }

    const first = quotas[0];
    const upd = first.updated_at ? new Date(first.updated_at * 1000).toTimeString().slice(0, 8) : "--";
    meta.textContent = `${quotas.map((q) => q.name).join(" · ")} · UPD ${upd}`;

    for (const p of quotas) {
      const block = document.createElement("div");
      block.className = "provider-block";

      if (p.status !== "ok" || !Array.isArray(p.groups) || p.groups.length === 0) {
        const err = document.createElement("div");
        err.className = "quota-error";
        err.textContent = `${p.name}: ${(p.status || "offline").toUpperCase()}${p.error ? ` — ${p.error}` : ""}`;
        block.appendChild(err);
        container.appendChild(block);
        continue;
      }

      for (const grp of p.groups) {
        const row = document.createElement("div");
        row.className = "quota-group-row";

        const gname = document.createElement("span");
        gname.className = "quota-group-name";
        gname.textContent = quotas.length > 1 ? `${p.name} · ${grp.name}` : grp.name;

        const bucketsEl = document.createElement("div");
        bucketsEl.className = "quota-buckets";

        for (const b of (grp.buckets || [])) {
          const item = document.createElement("div");
          item.className = "bucket-item";

          const lbl = document.createElement("span");
          lbl.className = "k";
          lbl.textContent = b.label || b.window || "--";

          const bar = document.createElement("div");
          bar.className = "led-bar";
          const mode = b.percent <= 10 ? "alert" : "accent";
          updateLedBar(bar, b.percent, mode, 16);

          const pct = document.createElement("span");
          pct.className = "v";
          pct.style.textAlign = "right";
          pct.textContent = `${Math.round(b.percent)}%`;
          if (b.percent <= 10) pct.classList.add("danger");
          else if (b.percent <= 20) pct.classList.add("warn");

          const rst = document.createElement("span");
          rst.className = "bucket-reset";
          rst.textContent = formatCountdown(b.reset_at);

          item.append(lbl, bar, pct, rst);
          bucketsEl.appendChild(item);
        }

        row.append(gname, bucketsEl);
        block.appendChild(row);
      }
      container.appendChild(block);
    }
  }

  const cpuRing = buildRing($("cpu-ring"));
  const gpuRing = buildRing($("gpu-ring"));

  function render(snap) {
    lastSnapshot = snap;
    const host = snap.host || {};
    const net = snap.network || {};
    const cpu = snap.cpu || {};
    const gpu = snap.gpu || {};
    const mem = snap.memory || {};

    $("host-name").textContent = host.name || "--";
    $("host-os").textContent = host.kernel ? `${host.os || ""} · ${host.kernel}` : (host.os || "--");
    $("host-uptime").textContent = formatUptime(host.uptime_s);
    $("host-ssh").classList.toggle("hidden", !host.ssh_active);

    const ageEl = $("data-age");
    const age = Number(snap.data_age_s || 0);
    ageEl.textContent = `${age.toFixed(1)}s`;
    ageEl.classList.toggle("danger", age >= 3.0);

    $("net-lan").textContent = net.lan_ip ? `${net.lan_ip}` : "--";
    $("net-direct").textContent = net.direct_ip || "--";
    $("net-proxy").textContent = net.proxy_ip || "--";
    $("net-same").classList.toggle("hidden", !(net.direct_ip && net.proxy_ip && net.direct_ip === net.proxy_ip));
    $("net-rx").textContent = formatSpeed(net.rx_bps);
    $("net-tx").textContent = formatSpeed(net.tx_bps);

    $("cpu-spec").textContent = `${cpu.model || "--"} · ${cpu.cores || 0}C/${cpu.threads || 0}T`;
    $("cpu-pct").textContent = `${Math.round(cpu.percent || 0)}%`;
    updateRing(cpuRing, cpu.percent || 0, 90);
    applyTemp($("cpu-temp"), cpu.temp_c);
    $("cpu-procs").textContent = String(cpu.processes || 0);
    $("cpu-avg").textContent = `${(cpu.avg_1m || 0).toFixed(1)}%`;
    $("cpu-peak").textContent = `${(cpu.peak_1m || 0).toFixed(1)}%`;
    updateLedBar($("cpu-avg-bar"), cpu.avg_1m || 0, "accent");
    updateLedBar($("cpu-peak-bar"), cpu.peak_1m || 0, (cpu.peak_1m || 0) >= 90 ? "alert" : "accent");
    renderSparkline(cpu.history_60s || []);

    const gpuOk = Boolean(gpu.available);
    $("gpu-content").classList.toggle("hidden", !gpuOk);
    $("gpu-empty").classList.toggle("hidden", gpuOk);
    $("gpu-model").textContent = gpuOk ? (gpu.model || "GPU") : "OFFLINE";
    if (gpuOk) {
      $("gpu-pct").textContent = `${Math.round(gpu.percent || 0)}%`;
      updateRing(gpuRing, gpu.percent || 0, 90);
      applyTemp($("gpu-temp"), gpu.temp_c);
      $("gpu-power").textContent = gpu.power_w != null ? `${gpu.power_w.toFixed(1)} W` : "--";
      if (gpu.vram_used_mb != null && gpu.vram_total_mb) {
        const vpct = (gpu.vram_used_mb / gpu.vram_total_mb) * 100;
        $("gpu-vram-txt").textContent = `${(gpu.vram_used_mb / 1024).toFixed(1)} / ${(gpu.vram_total_mb / 1024).toFixed(1)} GiB`;
        updateLedBar($("gpu-vram-bar"), vpct, vpct >= 90 ? "alert" : "accent");
      } else {
        $("gpu-vram-txt").textContent = "--";
        updateLedBar($("gpu-vram-bar"), 0, "accent");
      }
      const hasLimit = gpu.power_limit_w != null && gpu.power_limit_w > 0 && gpu.power_w != null;
      $("gpu-power-bar-wrap").classList.toggle("hidden", !hasLimit);
      if (hasLimit) {
        const ppct = (gpu.power_w / gpu.power_limit_w) * 100;
        $("gpu-power-limit").textContent = `${gpu.power_w.toFixed(0)} / ${gpu.power_limit_w.toFixed(0)} W`;
        updateLedBar($("gpu-power-bar"), ppct, ppct >= 90 ? "alert" : "accent");
      }
    }

    const memPct = Number(mem.percent || 0);
    updateLedBar($("mem-bar"), memPct, memPct >= 90 ? "alert" : "accent", 36);
    $("mem-txt").textContent = `${(mem.used_gib || 0).toFixed(1)} / ${(mem.total_gib || 0).toFixed(1)} GiB (${Math.round(memPct)}%)`;
    $("swap-txt").textContent = `SWAP ${Math.round(mem.swap_percent || 0)}%`;

    renderStorage(snap.storage);
    renderQuotas(snap.quotas);
  }

  async function poll() {
    if (inFlight) return;
    inFlight = true;
    try {
      const res = await fetch("/api/snapshot", { cache: "no-store" });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      render(await res.json());
    } catch (_) {
      const ageEl = $("data-age");
      ageEl.textContent = "STALE";
      ageEl.classList.add("danger");
      if (lastSnapshot) renderQuotas(lastSnapshot.quotas);
    } finally {
      inFlight = false;
    }
  }

  $("btn-refresh").addEventListener("click", async () => {
    const btn = $("btn-refresh");
    btn.disabled = true;
    btn.textContent = "SYNCING";
    try {
      await fetch("/api/refresh", { method: "POST" });
    } catch (_) {
      // ignore network blip; next poll reflects status
    }
    setTimeout(() => {
      btn.disabled = false;
      btn.textContent = "REFRESH";
      poll();
    }, 1200);
  });

  poll();
  setInterval(poll, 1000);
})();

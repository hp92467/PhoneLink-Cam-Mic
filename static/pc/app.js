(() => {
  "use strict";

  const HEADER_BYTES = 12;
  const PKT_VIDEO = 0x01;

  const $ = (id) => document.getElementById(id);
  const canvas = $("previewCanvas");
  const ctx = canvas.getContext("2d");

  const ui = {
    pillPhone: $("pillPhone"),
    pillPhoneText: $("pillPhoneText"),
    pillVcam: $("pillVcam"),
    pillVcamText: $("pillVcamText"),
    pillVaudio: $("pillVaudio"),
    pillVaudioText: $("pillVaudioText"),
    disconnectPhoneBtn: $("disconnectPhoneBtn"),
    stageViewport: $("stageViewport"),
    stageStandby: $("stageStandby"),
    standbyTitle: $("standbyTitle"),
    standbySub: $("standbySub"),
    recBadge: $("recBadge"),
    recTime: $("recTime"),
    rotateLeftBtn: $("rotateLeftBtn"),
    rotateRightBtn: $("rotateRightBtn"),
    mirrorBtn: $("mirrorBtn"),
    flipVBtn: $("flipVBtn"),
    fitModeBtn: $("fitModeBtn"),
    fitModeLabel: $("fitModeLabel"),
    preset60Btn: $("preset60Btn"),
    presetUltraBtn: $("presetUltraBtn"),
    snapshotBtn: $("snapshotBtn"),
    recordBtn: $("recordBtn"),
    recordBtnLabel: $("recordBtnLabel"),
    fullscreenBtn: $("fullscreenBtn"),
    mRes: $("mRes"),
    mFps: $("mFps"),
    mRtt: $("mRtt"),
    mBitrate: $("mBitrate"),
    mAudioDb: $("mAudioDb"),
    mAudioFill: $("mAudioFill"),
    ipSelect: $("ipSelect"),
    refreshNetBtn: $("refreshNetBtn"),
    qrImg: $("qrImg"),
    pinValue: $("pinValue"),
    refreshPinBtn: $("refreshPinBtn"),
    phoneUrlInput: $("phoneUrlInput"),
    copyUrlBtn: $("copyUrlBtn"),
    vcamBadge: $("vcamBadge"),
    vcamBackendSelect: $("vcamBackendSelect"),
    vcamResSelect: $("vcamResSelect"),
    vcamFpsSelect: $("vcamFpsSelect"),
    vcamToggleBtn: $("vcamToggleBtn"),
    vcamInfoText: $("vcamInfoText"),
    vaudioBadge: $("vaudioBadge"),
    vaudioDeviceSelect: $("vaudioDeviceSelect"),
    vaudioToggleBtn: $("vaudioToggleBtn"),
    testToneBtn: $("testToneBtn"),
    gainSlider: $("gainSlider"),
    gainVal: $("gainVal"),
    gateSlider: $("gateSlider"),
    gateVal: $("gateVal"),
    jitterSlider: $("jitterSlider"),
    jitterVal: $("jitterVal"),
    muteOutCheck: $("muteOutCheck"),
    audioBufStats: $("audioBufStats"),
    monBadge: $("monBadge"),
    monDeviceSelect: $("monDeviceSelect"),
    monGainSlider: $("monGainSlider"),
    monGainVal: $("monGainVal"),
    monToggleBtn: $("monToggleBtn"),
    mjpegUrlInput: $("mjpegUrlInput"),
    copyMjpegBtn: $("copyMjpegBtn"),
    remoteOfflineNote: $("remoteOfflineNote"),
    remoteControls: $("remoteControls"),
    rmFlipCamBtn: $("rmFlipCamBtn"),
    rmVideoToggleBtn: $("rmVideoToggleBtn"),
    rmAudioToggleBtn: $("rmAudioToggleBtn"),
    rmCameraSelect: $("rmCameraSelect"),
    rmResSelect: $("rmResSelect"),
    rmFpsSelect: $("rmFpsSelect"),
    rmQualitySlider: $("rmQualitySlider"),
    rmQualityVal: $("rmQualityVal"),
    rmAutoQualityCheck: $("rmAutoQualityCheck"),
    nativeCamCard: $("nativeCamCard"),
    nativeCamBadge: $("nativeCamBadge"),
    nativeCamDesc: $("nativeCamDesc"),
    switchPortraitBtn: $("switchPortraitBtn"),
    testCamPatternBtn: $("testCamPatternBtn"),
    openWinCamBtn: $("openWinCamBtn"),
    nativeMicCard: $("nativeMicCard"),
    nativeMicBadge: $("nativeMicBadge"),
    nativeMicDesc: $("nativeMicDesc"),
    verifyLoopbackBtn: $("verifyLoopbackBtn"),
    openVbCableBtn: $("openVbCableBtn"),
    openWinSoundBtn: $("openWinSoundBtn"),
    highBitrateWarn: $("highBitrateWarn"),
    fixBitrateBtn: $("fixBitrateBtn"),
    defaultAudioWarn: $("defaultAudioWarn"),
    defaultAudioWarnText: $("defaultAudioWarnText"),
    openMmsysBtn: $("openMmsysBtn"),
    openWinSoundWarnBtn: $("openWinSoundWarnBtn"),
    openMmsysSideBtn: $("openMmsysSideBtn"),
    verifyLoopbackSideBtn: $("verifyLoopbackSideBtn"),
    loopbackResultBox: $("loopbackResultBox"),
    callPresetBtn: $("callPresetBtn"),
    sysDefaultMic: $("sysDefaultMic"),
    rmTorchRow: $("rmTorchRow"),
    rmTorchBtn: $("rmTorchBtn"),
    rmZoomRow: $("rmZoomRow"),
    rmZoomSlider: $("rmZoomSlider"),
    rmZoomVal: $("rmZoomVal"),
    rmAecCheck: $("rmAecCheck"),
    rmNsCheck: $("rmNsCheck"),
    rmAgcCheck: $("rmAgcCheck"),
    diagDeps: $("diagDeps"),
    logList: $("logList"),
    toast: $("toast"),
    usbBadge: $("usbBadge"),
    usbInfoText: $("usbInfoText"),
    usbEnableBtn: $("usbEnableBtn"),
    usbOpenPhoneBtn: $("usbOpenPhoneBtn"),
    usbDisableBtn: $("usbDisableBtn"),
    usbUrlRow: $("usbUrlRow"),
    usbUrlInput: $("usbUrlInput"),
    copyUsbUrlBtn: $("copyUsbUrlBtn"),
    beautyEnableCheck: $("beautyEnableCheck"),
    beautyPresetRow: $("beautyPresetRow"),
    fxSmoothSlider: $("fxSmoothSlider"),
    fxSmoothVal: $("fxSmoothVal"),
    fxWhitenSlider: $("fxWhitenSlider"),
    fxWhitenVal: $("fxWhitenVal"),
    fxRosySlider: $("fxRosySlider"),
    fxRosyVal: $("fxRosyVal"),
    fxBrightSlider: $("fxBrightSlider"),
    fxBrightVal: $("fxBrightVal"),
    fxContrastSlider: $("fxContrastSlider"),
    fxContrastVal: $("fxContrastVal"),
    fxSharpenSlider: $("fxSharpenSlider"),
    fxSharpenVal: $("fxSharpenVal"),
    aiSegBadge: $("aiSegBadge"),
    bgModeRow: $("bgModeRow"),
    bgBlurCtrl: $("bgBlurCtrl"),
    fxBlurSlider: $("fxBlurSlider"),
    fxBlurVal: $("fxBlurVal"),
    bgColorCtrl: $("bgColorCtrl"),
    bgColorPicker: $("bgColorPicker"),
    bgPresetCtrl: $("bgPresetCtrl"),
    bgUploadInput: $("bgUploadInput"),
    customBgGrid: $("customBgGrid"),
    fxEdgeSlider: $("fxEdgeSlider"),
    fxEdgeVal: $("fxEdgeVal"),
    previewProcessedCheck: $("previewProcessedCheck"),
    fxProcMs: $("fxProcMs"),
  };

  let appState = null;
  let lastQrUrl = "";
  let decodingFrame = false;
  let pendingJpegBuffer = null;
  let lastFrameBitmap = null;
  let mediaRecorder = null;
  let recChunks = [];
  let recTimer = null;
  let recStartMs = 0;

  let toastTimer = null;
  function toast(msg) {
    ui.toast.textContent = msg;
    ui.toast.classList.remove("hidden");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => ui.toast.classList.add("hidden"), 2300);
  }

  async function postJson(url, body = {}) {
    const resp = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    return resp.json();
  }

  function copyText(text, label = "已复制") {
    if (navigator.clipboard?.writeText) {
      navigator.clipboard.writeText(text).then(() => toast(label)).catch(() => fallbackCopy(text, label));
    } else {
      fallbackCopy(text, label);
    }
  }

  function fallbackCopy(text, label) {
    const ta = document.createElement("textarea");
    ta.value = text;
    document.body.appendChild(ta);
    ta.select();
    document.execCommand("copy");
    document.body.removeChild(ta);
    toast(label);
  }

  // -------------------- Canvas Render --------------------
  function drawBitmap(source) {
    if (!source) return;
    const tf = appState?.vcam?.transform || { rotation: 0, mirror: false, flip_v: false, fit_mode: "contain" };
    const cw = canvas.width;
    const ch = canvas.height;
    const sw = source.width;
    const sh = source.height;
    const rot = ((tf.rotation || 0) % 360 + 360) % 360;
    const swapped = rot === 90 || rot === 270;
    const effW = swapped ? sh : sw;
    const effH = swapped ? sw : sh;

    const scale = tf.fit_mode === "cover"
      ? Math.max(cw / effW, ch / effH)
      : Math.min(cw / effW, ch / effH);

    ctx.save();
    ctx.imageSmoothingEnabled = true;
    ctx.imageSmoothingQuality = "high";
    ctx.fillStyle = "#05080f";
    ctx.fillRect(0, 0, cw, ch);
    ctx.translate(cw / 2, ch / 2);
    if (tf.mirror) ctx.scale(-1, 1);
    if (tf.flip_v) ctx.scale(1, -1);
    ctx.rotate((rot * Math.PI) / 180);
    ctx.scale(scale, scale);
    ctx.drawImage(source, -sw / 2, -sh / 2, sw, sh);
    ctx.restore();
  }

  async function renderJpegBuffer(buffer) {
    pendingJpegBuffer = buffer;
    if (decodingFrame) return;
    decodingFrame = true;
    while (pendingJpegBuffer !== null) {
      const nextBuf = pendingJpegBuffer;
      pendingJpegBuffer = null;
      try {
        const blob = new Blob([nextBuf], { type: "image/jpeg" });
        if (typeof createImageBitmap === "function") {
          const bmp = await createImageBitmap(blob, { premultiplyAlpha: "none", colorSpaceConversion: "none" });
          if (lastFrameBitmap?.close) lastFrameBitmap.close();
          lastFrameBitmap = bmp;
          drawBitmap(bmp);
        } else {
          const url = URL.createObjectURL(blob);
          await new Promise((resolve) => {
            const img = new Image();
            img.onload = () => {
              drawBitmap(img);
              URL.revokeObjectURL(url);
              resolve();
            };
            img.onerror = () => {
              URL.revokeObjectURL(url);
              resolve();
            };
            img.src = url;
          });
        }
      } catch (_err) {}
    }
    decodingFrame = false;
  }

  // -------------------- Populate Selects Safely --------------------
  function syncSelectOptions(selectEl, items, getValue, getLabel, selectedVal) {
    const sig = items.map((it) => `${getValue(it)}|${getLabel(it)}`).join("||");
    if (selectEl.dataset.sig !== sig) {
      selectEl.innerHTML = "";
      items.forEach((it) => {
        const opt = document.createElement("option");
        opt.value = String(getValue(it));
        opt.textContent = getLabel(it);
        selectEl.appendChild(opt);
      });
      selectEl.dataset.sig = sig;
    }
    if (selectedVal !== undefined && selectedVal !== null && document.activeElement !== selectEl) {
      selectEl.value = String(selectedVal);
    }
  }

  // -------------------- UI State Sync --------------------
  function applyState(s) {
    appState = s;
    const { network, phone, native, vcam, vaudio, effects, usb, env, logs } = s;

    // Header pills
    ui.pillPhone.classList.toggle("on", phone.connected);
    ui.pillPhoneText.textContent = phone.connected ? `已连接：${phone.device_name}` : "未连接手机";
    ui.disconnectPhoneBtn.classList.toggle("hidden", !phone.connected);

    ui.pillVcam.classList.toggle("on", vcam.running);
    ui.pillVcamText.textContent = vcam.running ? `摄像头：${vcam.device_name || "运行中"}` : "虚拟摄像头未启动";

    ui.pillVaudio.classList.toggle("on", vaudio.virtual_running && (!native?.selected_is_netease || native?.loopback_verified_ok));
    ui.pillVaudioText.textContent = vaudio.virtual_running
      ? (native?.loopback_verified_ok ? `原生麦克风就绪` : native?.selected_is_netease ? `麦克风无系统回环` : `麦克风输出中`)
      : "虚拟麦克风未启动";

    // Native readiness strip
    if (native) {
      const arch = vcam.obs_arch || {};
      ui.nativeCamCard.className = `native-card ${native.video_ready ? "ok" : "warn"}`;
      ui.nativeCamBadge.className = `badge ${native.video_ready ? "on" : "warn"}`;
      ui.nativeCamBadge.textContent = native.video_ready ? "已就绪" : "未启动";
      if (ui.testCamPatternBtn) {
        ui.testCamPatternBtn.textContent = vcam.test_pattern_active ? "关闭彩条测试" : "持续彩条测试";
        ui.testCamPatternBtn.className = `btn xs ${vcam.test_pattern_active ? "danger" : "primary"}`;
      }
      const archNote = arch.x64_registered && arch.x86_registered ? "64/32 位均已注册" : arch.x64_registered ? "仅 64 位注册" : "驱动未注册";
      ui.nativeCamDesc.textContent = native.video_ready
        ? `输出：${native.video_device_name}（${archNote}），在 QQ/微信/飞书视频设置中直接选用。`
        : `请启动虚拟摄像头（${archNote}）。`;
      ui.switchPortraitBtn.classList.toggle(
        "hidden",
        !(phone.connected && phone.is_portrait && vcam.width > vcam.height)
      );

      const lb = vaudio.last_loopback_result;
      if (native.has_vb_cable && native.loopback_verified_ok) {
        ui.nativeMicCard.className = "native-card ok";
        ui.nativeMicBadge.className = "badge on";
        ui.nativeMicBadge.textContent = "已打通";
        ui.nativeMicDesc.textContent = `真实回环通过！在 QQ/微信/飞书麦克风中选择「${native.recommended_mic_name}」。`;
        ui.openVbCableBtn.classList.add("hidden");
      } else if (native.has_vb_cable) {
        ui.nativeMicCard.className = "native-card ok";
        ui.nativeMicBadge.className = "badge on";
        ui.nativeMicBadge.textContent = "已安装 VB-Cable";
        ui.nativeMicDesc.textContent = `选择「CABLE Input」输出，QQ/微信/飞书麦克风选择「${native.recommended_mic_name || "CABLE Output"}」，建议点击检测回环。`;
        ui.openVbCableBtn.classList.add("hidden");
      } else if (native.selected_is_netease || (lb && !lb.ok)) {
        ui.nativeMicCard.className = "native-card warn";
        ui.nativeMicBadge.className = "badge warn";
        ui.nativeMicBadge.textContent = "需要 VB-Cable";
        ui.nativeMicDesc.textContent = "当前「网易虚拟音频设备」实测无系统回环，QQ/微信/飞书收不到声音。请运行 install_vbcable.bat 安装 VB-Cable。";
        ui.openVbCableBtn.classList.remove("hidden");
      } else {
        ui.nativeMicCard.className = "native-card warn";
        ui.nativeMicBadge.className = "badge warn";
        ui.nativeMicBadge.textContent = "未就绪";
        ui.nativeMicDesc.textContent = "安装 VB-Cable 后，手机即可作为原生 Windows 麦克风供所有软件使用。";
        ui.openVbCableBtn.classList.remove("hidden");
      }

      if (ui.sysDefaultMic) {
        ui.sysDefaultMic.textContent = native.default_mic_name || "未设置";
      }

      // Detect VB-Cable default speaker hijack or NetEase default mic trap!
      const warnings = [];
      if (native.default_speaker_is_cable) {
        warnings.push("系统默认「播放设备」被切换成了 CABLE Input，这会导致你听不到 QQ/电脑声音！请在「经典声音面板 → 播放」中把扬声器/耳机改回默认设备。");
      }
      if (native.has_vb_cable && !native.default_mic_is_cable) {
        warnings.push(`系统默认「麦克风」当前是「${native.default_mic_name || "其他设备"}」，不是 CABLE Output！请在「录制」中把 CABLE Output 设为默认，或在 QQ/微信/飞书里手动选择 CABLE Output。`);
      }
      ui.defaultAudioWarn.classList.toggle("hidden", warnings.length === 0);
      if (warnings.length > 0) {
        ui.defaultAudioWarnText.textContent = warnings.join(" ");
      }

      if (lb && lb.message) {
        ui.loopbackResultBox.classList.remove("hidden");
        ui.loopbackResultBox.className = `loopback-box ${lb.ok ? "ok" : "warn"}`;
        ui.loopbackResultBox.textContent = lb.message;
      }
    }

    ui.highBitrateWarn.classList.toggle("hidden", !phone.high_bitrate_warning);

    // Standby overlay
    if (!phone.connected) {
      ui.stageStandby.classList.remove("hidden");
      ui.standbyTitle.textContent = "等待手机扫码连接";
      ui.standbySub.textContent = "使用手机浏览器扫描右侧二维码，无需安装 App";
    } else if (!phone.video_active) {
      ui.stageStandby.classList.remove("hidden");
      ui.standbyTitle.textContent = "手机摄像头已暂停";
      ui.standbySub.textContent = phone.audio_active ? "手机麦克风仍在实时传输" : "请在手机端或「手机远控」中开启摄像头";
    } else {
      ui.stageStandby.classList.add("hidden");
    }

    // Transform buttons
    const tf = vcam.transform || {};
    ui.mirrorBtn.classList.toggle("active", !!tf.mirror);
    ui.flipVBtn.classList.toggle("active", !!tf.flip_v);
    ui.fitModeLabel.textContent = tf.fit_mode === "cover" ? "铺满裁剪" : "完整显示";
    ui.fitModeBtn.classList.toggle("active", tf.fit_mode === "cover");

    // Metrics
    const [rw, rh] = phone.resolution || [0, 0];
    ui.mRes.textContent = rw > 0 ? `${rw} × ${rh}` : "-- × --";
    ui.mFps.textContent = `${phone.recv_fps || 0} fps`;
    ui.mRtt.textContent = phone.rtt_ms != null ? `${Math.round(phone.rtt_ms)} ms` : "-- ms";
    ui.mBitrate.textContent = `${Math.round(phone.video_kbps || 0)} / ${Math.round(phone.audio_kbps || 0)} kbps`;

    const db = Number(vaudio.input_rms_db ?? -96);
    ui.mAudioDb.textContent = db <= -90 ? "-∞ dB" : `${db.toFixed(1)} dB${vaudio.clipping ? " !" : ""}`;
    const pct = Math.max(0, Math.min(100, ((db + 60) / 60) * 100));
    ui.mAudioFill.style.width = `${pct}%`;

    // USB Wired Mode
    if (usb) {
      const usbOk = !!usb.reverse_active || (usb.usb_interfaces || []).length > 0;
      ui.usbBadge.className = `badge ${usbOk ? "on" : ""}`;
      ui.usbBadge.textContent = usb.reverse_active ? "ADB 隧道已通" : (usb.usb_interfaces || []).length > 0 ? "USB 网卡已连接" : "未开启";
      const devList = (usb.devices || []).map((d) => `${d.model}(${d.state})`).join("、");
      ui.usbInfoText.textContent = usb.reverse_active
        ? `安卓有线隧道已就绪（${devList || "已连接"}），延迟通常 2–5 ms。`
        : usb.adb_found
          ? (devList ? `已检测到 USB 设备：${devList}` : "已找到 adb.exe，插上安卓数据线并开启 USB 调试即可使用。")
          : "未找到 adb.exe；iPhone / 安卓可直接开启「USB 网络共享」。";
      ui.usbDisableBtn.classList.toggle("hidden", !usb.reverse_active);
      ui.usbUrlRow.classList.toggle("hidden", !usb.reverse_active);
      if (usb.usb_url) ui.usbUrlInput.value = usb.usb_url;
    }

    // Beauty & Virtual Background
    if (effects) {
      const bt = effects.beauty || {};
      const bg = effects.background || {};
      ui.beautyEnableCheck.checked = !!bt.enabled;
      ui.beautyPresetRow.querySelectorAll("button").forEach((b) => {
        b.classList.toggle("active", b.dataset.preset === bt.preset);
      });
      const setSlider = (el, label, val) => {
        if (document.activeElement !== el) el.value = String(val);
        label.textContent = String(val);
      };
      setSlider(ui.fxSmoothSlider, ui.fxSmoothVal, bt.smooth ?? 38);
      setSlider(ui.fxWhitenSlider, ui.fxWhitenVal, bt.whiten ?? 18);
      setSlider(ui.fxRosySlider, ui.fxRosyVal, bt.rosy ?? 14);
      setSlider(ui.fxBrightSlider, ui.fxBrightVal, bt.brightness ?? 0);
      setSlider(ui.fxContrastSlider, ui.fxContrastVal, bt.contrast ?? 0);
      setSlider(ui.fxSharpenSlider, ui.fxSharpenVal, bt.sharpen ?? 20);

      ui.aiSegBadge.className = `badge ${effects.ai_segmentation_ready ? "on" : "warn"}`;
      ui.aiSegBadge.textContent = effects.ai_segmentation_ready ? "AI 抠像已就绪" : "基础羽化";
      ui.bgModeRow.querySelectorAll("button").forEach((b) => {
        b.classList.toggle("active", b.dataset.mode === bg.mode);
      });
      ui.bgBlurCtrl.classList.toggle("hidden", bg.mode !== "blur");
      ui.bgColorCtrl.classList.toggle("hidden", bg.mode !== "color");
      ui.bgPresetCtrl.classList.toggle("hidden", bg.mode !== "preset");
      setSlider(ui.fxBlurSlider, ui.fxBlurVal, bg.blur_strength ?? 31);
      setSlider(ui.fxEdgeSlider, ui.fxEdgeVal, bg.edge_smooth ?? 7);
      if (bg.color_hex && document.activeElement !== ui.bgColorPicker) {
        ui.bgColorPicker.value = bg.color_hex;
      }
      ui.bgPresetCtrl.querySelectorAll(".bg-thumb").forEach((b) => {
        b.classList.toggle("active", bg.mode === "preset" && b.dataset.presetBg === bg.preset_id);
      });
      ui.previewProcessedCheck.checked = s.preview_processed !== false;
      ui.fxProcMs.textContent = `${effects.last_proc_ms ?? 0} ms`;

      const customFiles = effects.custom_backgrounds || [];
      const customSig = customFiles.join("|") + "|" + (bg.mode === "custom" ? bg.custom_file : "");
      if (ui.customBgGrid.dataset.sig !== customSig) {
        ui.customBgGrid.dataset.sig = customSig;
        ui.customBgGrid.innerHTML = customFiles
          .map(
            (fn) =>
              `<div class="bg-thumb ${bg.mode === "custom" && bg.custom_file === fn ? "active" : ""}" data-custom-bg="${fn}"><img src="/api/effects/bg/custom/${encodeURIComponent(fn)}" alt="${fn}" /><span>自定义</span><button type="button" class="bg-del-btn" data-del-bg="${fn}" title="删除">×</button></div>`
          )
          .join("");
        ui.customBgGrid.querySelectorAll("[data-custom-bg]").forEach((el) => {
          el.addEventListener("click", (ev) => {
            if (ev.target.closest("[data-del-bg]")) return;
            postJson("/api/effects", { background: { mode: "custom", custom_file: el.dataset.customBg } });
          });
        });
        ui.customBgGrid.querySelectorAll("[data-del-bg]").forEach((btn) => {
          btn.addEventListener("click", (ev) => {
            ev.stopPropagation();
            postJson("/api/effects", { action: "delete_bg", filename: btn.dataset.delBg });
          });
        });
      }
    }

    // Connect Tab
    syncSelectOptions(
      ui.ipSelect,
      network.interfaces || [],
      (i) => i.ip,
      (i) => `${i.name} · ${i.ip}${i.recommended ? " (推荐)" : i.kind === "usb" ? " (USB 有线)" : i.kind === "proxy" ? " (代理/VPN)" : i.kind === "virtual" ? " (虚拟网卡)" : ""}`,
      network.selected_ip
    );
    ui.pinValue.textContent = network.pin || "------";
    ui.phoneUrlInput.value = network.phone_url || "";
    ui.mjpegUrlInput.value = network.mjpeg_url || "";

    if (network.phone_url && network.phone_url !== lastQrUrl) {
      lastQrUrl = network.phone_url;
      ui.qrImg.src = `/api/qr.svg?url=${encodeURIComponent(network.phone_url)}&t=${Date.now()}`;
    }

    // Virtual Camera
    ui.vcamBadge.className = `badge ${vcam.running ? "on" : ""}`;
    ui.vcamBadge.textContent = vcam.running ? `运行中 · ${vcam.frames_sent} 帧` : "未运行";
    ui.vcamToggleBtn.textContent = vcam.running ? "停止虚拟摄像头" : "启动虚拟摄像头";
    ui.vcamToggleBtn.className = `btn flex-1 ${vcam.running ? "danger" : "primary"}`;
    syncSelectOptions(
      ui.vcamBackendSelect,
      vcam.backends || [],
      (b) => b.id,
      (b) => `${b.label}${b.available ? " (已就绪)" : b.driver_installed ? " (缺少 pyvirtualcam)" : " (未安装驱动)"}`,
      vcam.backend
    );
    if (document.activeElement !== ui.vcamResSelect) {
      ui.vcamResSelect.value = `${vcam.width}x${vcam.height}`;
    }
    if (document.activeElement !== ui.vcamFpsSelect) {
      ui.vcamFpsSelect.value = String(vcam.fps);
    }
    if (vcam.last_error) {
      ui.vcamInfoText.innerHTML = `<span class="diag-no">${vcam.last_error}</span>`;
    } else if (vcam.running) {
      ui.vcamInfoText.innerHTML = `正在向 <strong>${vcam.device_name}</strong> 推送 ${vcam.width}×${vcam.height} @ ${vcam.fps}fps。在微信 / 腾讯会议 / Zoom 视频设置中选择该设备即可。`;
    } else {
      ui.vcamInfoText.innerHTML = `在微信 / 腾讯会议 / Zoom 视频设置中选择 <strong>OBS Virtual Camera</strong>。`;
    }

    // Virtual Audio
    ui.vaudioBadge.className = `badge ${vaudio.virtual_running ? "on" : ""}`;
    ui.vaudioBadge.textContent = vaudio.virtual_running ? "运行中" : "未运行";
    ui.vaudioToggleBtn.textContent = vaudio.virtual_running ? "停止音频输出" : "启动音频输出";
    ui.vaudioToggleBtn.className = `btn flex-1 ${vaudio.virtual_running ? "danger" : "primary"}`;
    syncSelectOptions(
      ui.vaudioDeviceSelect,
      vaudio.output_devices || [],
      (d) => d.index,
      (d) => `[${d.tag}] ${d.name} (${d.host_api})`,
      vaudio.virtual_device_index ?? (vaudio.output_devices?.[0]?.index ?? "")
    );
    syncSelectOptions(
      ui.monDeviceSelect,
      vaudio.output_devices || [],
      (d) => d.index,
      (d) => `${d.name} (${d.host_api})`,
      vaudio.monitor_device_index ?? (vaudio.output_devices?.find((d) => !d.is_virtual)?.index ?? "")
    );

    if (document.activeElement !== ui.gainSlider) {
      ui.gainSlider.value = String(Math.round((vaudio.gain || 1) * 100));
    }
    ui.gainVal.textContent = `${Math.round((vaudio.gain || 1) * 100)}%`;

    if (document.activeElement !== ui.gateSlider) {
      ui.gateSlider.value = String(Math.round(vaudio.noise_gate_db ?? -60));
    }
    ui.gateVal.textContent = (vaudio.noise_gate_db ?? -60) <= -59 ? "关闭" : `${Math.round(vaudio.noise_gate_db)} dB`;

    if (document.activeElement !== ui.jitterSlider) {
      ui.jitterSlider.value = String(vaudio.jitter_ms ?? 80);
    }
    ui.jitterVal.textContent = `${vaudio.jitter_ms ?? 80} ms`;

    ui.muteOutCheck.checked = !!vaudio.muted;
    ui.audioBufStats.textContent = `缓冲 ${vaudio.buffered_ms ?? 0}ms · 欠载 ${vaudio.underruns ?? 0} · 独立音频通道：${phone.audio_ws_connected ? "已连接" : "复用主通道"}`;

    ui.monBadge.className = `badge ${vaudio.monitor_running ? "on" : ""}`;
    ui.monBadge.textContent = vaudio.monitor_running ? "监听中" : "已关闭";
    ui.monToggleBtn.textContent = vaudio.monitor_running ? "关闭本地监听" : "开启本地监听（请戴耳机）";
    ui.monToggleBtn.className = `btn flex-1 ${vaudio.monitor_running ? "danger" : "ghost"}`;
    if (document.activeElement !== ui.monGainSlider) {
      ui.monGainSlider.value = String(Math.round((vaudio.monitor_gain ?? 0.65) * 100));
    }
    ui.monGainVal.textContent = `${Math.round((vaudio.monitor_gain ?? 0.65) * 100)}%`;

    // Remote Tab
    ui.remoteOfflineNote.classList.toggle("hidden", phone.connected);
    ui.remoteControls.classList.toggle("disabled-panel", !phone.connected);
    if (phone.connected) {
      ui.rmVideoToggleBtn.textContent = phone.video_active ? "暂停摄像头" : "恢复摄像头";
      ui.rmVideoToggleBtn.className = `btn flex-1 ${phone.video_active ? "primary" : "danger"}`;
      ui.rmAudioToggleBtn.textContent = phone.audio_active ? "静音麦克风" : "开启麦克风";
      ui.rmAudioToggleBtn.className = `btn flex-1 ${phone.audio_active ? "primary" : "danger"}`;

      const pSettings = phone.settings || {};
      syncSelectOptions(
        ui.rmCameraSelect,
        phone.cameras || [],
        (c) => c.deviceId,
        (c) => c.label,
        pSettings.videoDeviceId
      );
      if (pSettings.resPreset && document.activeElement !== ui.rmResSelect) {
        ui.rmResSelect.value = pSettings.resPreset;
      }
      if (pSettings.targetFps && document.activeElement !== ui.rmFpsSelect) {
        ui.rmFpsSelect.value = String(pSettings.targetFps);
      }
      if (pSettings.quality && document.activeElement !== ui.rmQualitySlider) {
        ui.rmQualitySlider.value = String(pSettings.quality);
        ui.rmQualityVal.textContent = `${pSettings.quality}%${pSettings.autoQuality ? " (自动)" : ""}`;
      }
      if (ui.rmAutoQualityCheck && typeof pSettings.autoQuality === "boolean") {
        ui.rmAutoQualityCheck.checked = pSettings.autoQuality;
      }
      ui.rmAecCheck.checked = pSettings.aec !== false;
      ui.rmNsCheck.checked = pSettings.ns !== false;
      ui.rmAgcCheck.checked = pSettings.agc !== false;

      const caps = phone.capabilities || {};
      ui.rmTorchRow.classList.toggle("hidden", !caps.torchSupported);
      ui.rmTorchBtn.textContent = caps.torchOn ? "关闭补光灯" : "开启补光灯";
      ui.rmTorchBtn.className = `btn sm ${caps.torchOn ? "primary" : "ghost"}`;

      ui.rmZoomRow.classList.toggle("hidden", !caps.zoomSupported);
      if (caps.zoomSupported && document.activeElement !== ui.rmZoomSlider) {
        ui.rmZoomSlider.min = String(caps.zoomMin || 1);
        ui.rmZoomSlider.max = String(caps.zoomMax || 5);
        ui.rmZoomSlider.step = String(caps.zoomStep || 0.1);
        ui.rmZoomSlider.value = String(caps.zoomVal || 1);
        ui.rmZoomVal.textContent = `${Number(caps.zoomVal || 1).toFixed(1)}×`;
      }
    }

    // Diagnostics & Logs
    const deps = [
      ["OpenCV 高速解码", env.cv2_installed],
      ["pyvirtualcam 虚拟摄像头库", env.pyvirtualcam_installed],
      ["sounddevice 音频输出库", env.sounddevice_installed],
      ["qrcode 离线二维码库", env.qrcode_installed],
      ["pystray 系统托盘图标", env.tray_installed],
      ["ONNX AI 虚拟背景抠像", effects?.ai_segmentation_ready, effects?.ai_backend],
      ["检测到系统虚拟摄像头", (vcam.detected_cameras || []).length > 0, (vcam.detected_cameras || []).map((c) => c.name).join("、")],
      ["检测到虚拟麦克风输入", (vaudio.virtual_input_devices || []).length > 0, (vaudio.virtual_input_devices || []).map((d) => d.name).join("、")],
    ];
    ui.diagDeps.innerHTML = deps
      .map(
        ([label, ok, extra]) =>
          `<div class="diag-item"><span>${label}${extra ? `<br><small style="color:#64748b">${extra}</small>` : ""}</span><strong class="${ok ? "diag-ok" : "diag-no"}">${ok ? "已就绪" : "未检测到"}</strong></div>`
      )
      .join("");

    const logHtml = (logs || [])
      .slice()
      .reverse()
      .map((l) => `<div class="log-line ${l.level || ""}">[${l.time}] ${l.msg}</div>`)
      .join("");
    ui.logList.innerHTML = logHtml || `<div class="log-line">暂无日志</div>`;
  }

  // -------------------- Viewer WebSocket --------------------
  function connectViewerWs() {
    const proto = location.protocol === "https:" ? "wss:" : "ws:";
    const ws = new WebSocket(`${proto}//${location.host}/ws/viewer`);
    ws.binaryType = "arraybuffer";

    ws.onmessage = (ev) => {
      if (typeof ev.data === "string") {
        try {
          const msg = JSON.parse(ev.data);
          if (msg.type === "state") applyState(msg.data);
        } catch (_e) {}
      } else if (ev.data instanceof ArrayBuffer && ev.data.byteLength > HEADER_BYTES) {
        const dv = new DataView(ev.data);
        const type = dv.getUint8(0);
        if (type === PKT_VIDEO) {
          renderJpegBuffer(ev.data.slice(HEADER_BYTES));
        }
      }
    };

    ws.onclose = () => {
      setTimeout(connectViewerWs, 1500);
    };
  }

  // -------------------- Recording (WebM) --------------------
  function formatDuration(sec) {
    const m = Math.floor(sec / 60);
    const s = sec % 60;
    return `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
  }

  function toggleRecord() {
    if (mediaRecorder && mediaRecorder.state === "recording") {
      mediaRecorder.stop();
      return;
    }
    if (!canvas.captureStream || typeof MediaRecorder === "undefined") {
      toast("当前浏览器不支持录制功能");
      return;
    }
    const stream = canvas.captureStream(30);
    const mime = MediaRecorder.isTypeSupported("video/webm;codecs=vp9")
      ? "video/webm;codecs=vp9"
      : "video/webm";
    recChunks = [];
    mediaRecorder = new MediaRecorder(stream, { mimeType: mime, videoBitsPerSecond: 4_000_000 });
    mediaRecorder.ondataavailable = (ev) => {
      if (ev.data && ev.data.size > 0) recChunks.push(ev.data);
    };
    mediaRecorder.onstop = () => {
      clearInterval(recTimer);
      ui.recBadge.classList.add("hidden");
      ui.recordBtn.classList.remove("danger");
      ui.recordBtnLabel.textContent = "录制";
      const blob = new Blob(recChunks, { type: "video/webm" });
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = `phonelink_${new Date().toISOString().replace(/[:.]/g, "-").slice(0, 19)}.webm`;
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 5000);
      toast("录制已保存");
    };
    mediaRecorder.start(250);
    recStartMs = Date.now();
    ui.recBadge.classList.remove("hidden");
    ui.recordBtn.classList.add("danger");
    ui.recordBtnLabel.textContent = "停止";
    ui.recTime.textContent = "00:00";
    recTimer = setInterval(() => {
      ui.recTime.textContent = formatDuration(Math.floor((Date.now() - recStartMs) / 1000));
    }, 500);
  }

  // -------------------- Event Bindings --------------------
  document.querySelectorAll(".tab").forEach((btn) => {
    btn.addEventListener("click", () => {
      const target = btn.dataset.tab;
      document.querySelectorAll(".tab").forEach((b) => b.classList.toggle("active", b === btn));
      document.querySelectorAll(".panel").forEach((p) => p.classList.toggle("active", p.id === `tab-${target}`));
    });
  });

  ui.ipSelect.addEventListener("change", async () => {
    await postJson("/api/network/select", { ip: ui.ipSelect.value });
    toast("已切换局域网地址");
  });

  ui.refreshNetBtn.addEventListener("click", async () => {
    await postJson("/api/network/refresh");
    toast("已刷新网络接口");
  });

  ui.refreshPinBtn.addEventListener("click", async () => {
    await postJson("/api/pin/refresh");
    toast("已生成新配对码");
  });

  ui.copyUrlBtn.addEventListener("click", () => copyText(ui.phoneUrlInput.value, "已复制手机连接链接"));
  ui.copyMjpegBtn.addEventListener("click", () => copyText(ui.mjpegUrlInput.value, "已复制 MJPEG 流地址"));
  ui.copyUsbUrlBtn.addEventListener("click", () => copyText(ui.usbUrlInput.value, "已复制 USB 有线链接"));

  // USB Wired Mode
  ui.usbEnableBtn.addEventListener("click", async () => {
    const r = await postJson("/api/usb", { action: "enable" });
    toast(r.message || (r.ok ? "USB 隧道已建立" : "开启失败"));
  });
  ui.usbDisableBtn.addEventListener("click", async () => {
    const r = await postJson("/api/usb", { action: "disable" });
    toast(r.message || "已关闭 USB 隧道");
  });
  ui.usbOpenPhoneBtn.addEventListener("click", async () => {
    const r = await postJson("/api/usb", { action: "open_phone" });
    toast(r.message || "已发送打开请求");
  });

  // Beauty & Virtual Background Controls
  ui.beautyEnableCheck.addEventListener("change", () => {
    postJson("/api/effects", { beauty: { enabled: ui.beautyEnableCheck.checked } });
  });
  ui.beautyPresetRow.querySelectorAll("button").forEach((btn) => {
    btn.addEventListener("click", () => {
      postJson("/api/effects", { beauty: { preset: btn.dataset.preset } });
    });
  });
  const bindBeautySlider = (el, label, key) => {
    el.addEventListener("input", () => { label.textContent = el.value; });
    el.addEventListener("change", () => {
      postJson("/api/effects", { beauty: { enabled: true, [key]: Number(el.value) } });
    });
  };
  bindBeautySlider(ui.fxSmoothSlider, ui.fxSmoothVal, "smooth");
  bindBeautySlider(ui.fxWhitenSlider, ui.fxWhitenVal, "whiten");
  bindBeautySlider(ui.fxRosySlider, ui.fxRosyVal, "rosy");
  bindBeautySlider(ui.fxBrightSlider, ui.fxBrightVal, "brightness");
  bindBeautySlider(ui.fxContrastSlider, ui.fxContrastVal, "contrast");
  bindBeautySlider(ui.fxSharpenSlider, ui.fxSharpenVal, "sharpen");

  ui.bgModeRow.querySelectorAll("button").forEach((btn) => {
    btn.addEventListener("click", () => {
      postJson("/api/effects", { background: { mode: btn.dataset.mode } });
    });
  });
  ui.fxBlurSlider.addEventListener("input", () => { ui.fxBlurVal.textContent = ui.fxBlurSlider.value; });
  ui.fxBlurSlider.addEventListener("change", () => {
    postJson("/api/effects", { background: { mode: "blur", blur_strength: Number(ui.fxBlurSlider.value) } });
  });
  ui.fxEdgeSlider.addEventListener("input", () => { ui.fxEdgeVal.textContent = ui.fxEdgeSlider.value; });
  ui.fxEdgeSlider.addEventListener("change", () => {
    postJson("/api/effects", { background: { edge_smooth: Number(ui.fxEdgeSlider.value) } });
  });
  ui.bgColorPicker.addEventListener("change", () => {
    postJson("/api/effects", { background: { mode: "color", color_hex: ui.bgColorPicker.value } });
  });
  document.querySelectorAll(".swatch").forEach((btn) => {
    btn.addEventListener("click", () => {
      ui.bgColorPicker.value = btn.dataset.color;
      postJson("/api/effects", { background: { mode: "color", color_hex: btn.dataset.color } });
    });
  });
  ui.bgPresetCtrl.querySelectorAll(".bg-thumb").forEach((btn) => {
    btn.addEventListener("click", () => {
      postJson("/api/effects", { background: { mode: "preset", preset_id: btn.dataset.presetBg } });
    });
  });
  ui.bgUploadInput.addEventListener("change", async () => {
    const file = ui.bgUploadInput.files?.[0];
    if (!file) return;
    const fd = new FormData();
    fd.append("file", file);
    const r = await fetch("/api/effects/upload_bg", { method: "POST", body: fd }).then((x) => x.json());
    toast(r.ok ? "背景图已上传并启用" : (r.message || "上传失败"));
    ui.bgUploadInput.value = "";
  });
  ui.previewProcessedCheck.addEventListener("change", () => {
    postJson("/api/effects", { preview_processed: ui.previewProcessedCheck.checked });
  });

  ui.disconnectPhoneBtn.addEventListener("click", async () => {
    await postJson("/api/phone/cmd", { action: "disconnect" });
    toast("已断开手机");
  });

  // Transforms
  const updateTransform = async (patch) => {
    await postJson("/api/vcam", { action: "transform", ...patch });
    if (lastFrameBitmap) drawBitmap(lastFrameBitmap);
  };
  ui.rotateLeftBtn.addEventListener("click", () => {
    const cur = appState?.vcam?.transform?.rotation || 0;
    updateTransform({ rotation: (cur + 270) % 360 });
  });
  ui.rotateRightBtn.addEventListener("click", () => {
    const cur = appState?.vcam?.transform?.rotation || 0;
    updateTransform({ rotation: (cur + 90) % 360 });
  });
  ui.mirrorBtn.addEventListener("click", () => {
    updateTransform({ mirror: !appState?.vcam?.transform?.mirror });
  });
  ui.flipVBtn.addEventListener("click", () => {
    updateTransform({ flip_v: !appState?.vcam?.transform?.flip_v });
  });
  ui.fitModeBtn.addEventListener("click", () => {
    const next = appState?.vcam?.transform?.fit_mode === "cover" ? "contain" : "cover";
    updateTransform({ fit_mode: next });
  });

  ui.snapshotBtn.addEventListener("click", async () => {
    const res = await fetch("/snapshot.jpg?save=1").then((r) => r.json());
    if (res.ok) toast(`已保存截图：${res.filename}`);
  });
  ui.recordBtn.addEventListener("click", toggleRecord);
  ui.fullscreenBtn.addEventListener("click", () => {
    if (document.fullscreenElement) {
      document.exitFullscreen();
    } else {
      ui.stageViewport.requestFullscreen?.();
    }
  });

  // Virtual Camera
  ui.vcamToggleBtn.addEventListener("click", async () => {
    if (appState?.vcam?.running) {
      const r = await postJson("/api/vcam", { action: "stop" });
      toast(r.message || "已停止");
    } else {
      const [w, h] = ui.vcamResSelect.value.split("x").map(Number);
      const r = await postJson("/api/vcam", {
        action: "start",
        backend: ui.vcamBackendSelect.value,
        width: w,
        height: h,
        fps: Number(ui.vcamFpsSelect.value),
      });
      toast(r.message || (r.ok ? "已启动" : "启动失败"));
    }
  });

  // Virtual Audio
  ui.vaudioToggleBtn.addEventListener("click", async () => {
    if (appState?.vaudio?.virtual_running) {
      const r = await postJson("/api/vaudio", { action: "stop_virtual" });
      toast(r.message || "已停止");
    } else {
      const r = await postJson("/api/vaudio", {
        action: "start_virtual",
        device_index: ui.vaudioDeviceSelect.value,
      });
      toast(r.message || (r.ok ? "已启动" : "启动失败"));
    }
  });

  ui.testToneBtn.addEventListener("click", async () => {
    const r = await postJson("/api/vaudio", { action: "test_tone" });
    toast(r.message || "已触发测试");
  });

  const runLoopbackVerify = async () => {
    toast("正在向虚拟音频通道发送探测音并检测回环...");
    const r = await postJson("/api/vaudio", {
      action: "verify_loopback",
      device_index: ui.vaudioDeviceSelect.value,
    });
    toast(r.ok ? "回环检测通过！" : "未检测到回环，请查看提示");
  };
  ui.verifyLoopbackBtn.addEventListener("click", runLoopbackVerify);
  ui.verifyLoopbackSideBtn.addEventListener("click", runLoopbackVerify);

  ui.callPresetBtn.addEventListener("click", async () => {
    const r = await postJson("/api/vaudio", { action: "preset_call" });
    toast(r.message || "已应用通话参数");
  });

  ui.openWinCamBtn.addEventListener("click", () => postJson("/api/system/open_settings", { target: "camera" }));
  ui.testCamPatternBtn.addEventListener("click", async () => {
    const currentlyOn = !!appState?.vcam?.test_pattern_active;
    const r = await postJson("/api/vcam", { action: "test_pattern", enabled: !currentlyOn, seconds: 15 });
    toast(r.message || "已切换彩条测试");
  });
  ui.openWinSoundBtn.addEventListener("click", () => postJson("/api/system/open_settings", { target: "sound" }));
  ui.openWinSoundWarnBtn.addEventListener("click", () => postJson("/api/system/open_settings", { target: "sound" }));
  ui.openMmsysBtn.addEventListener("click", () => postJson("/api/system/open_settings", { target: "mmsys" }));
  ui.openMmsysSideBtn.addEventListener("click", () => postJson("/api/system/open_settings", { target: "mmsys" }));

  ui.preset60Btn.addEventListener("click", async () => {
    const isPortrait = !!appState?.phone?.is_portrait;
    const w = isPortrait ? 1080 : 1920;
    const h = isPortrait ? 1920 : 1080;
    const r = await postJson("/api/vcam", {
      action: "start",
      backend: ui.vcamBackendSelect.value || "obs",
      width: w,
      height: h,
      fps: 60,
    });
    if (appState?.phone?.connected) {
      if (appState?.phone?.settings?.resPreset !== "1080p") {
        await postJson("/api/phone/cmd", { action: "setResolution", value: "1080p" });
      }
      await postJson("/api/phone/cmd", { action: "setAutoQuality", value: true });
      await postJson("/api/phone/cmd", { action: "setFps", value: 60 });
    }
    toast(r.ok ? `已切换为 1080p 60帧超清流畅模式（${w}×${h}@60fps）` : (r.message || "切换失败"));
  });

  ui.presetUltraBtn.addEventListener("click", async () => {
    const isPortrait = !!appState?.phone?.is_portrait;
    const w = isPortrait ? 1440 : 2560;
    const h = isPortrait ? 2560 : 1440;
    const r = await postJson("/api/vcam", {
      action: "start",
      backend: ui.vcamBackendSelect.value || "obs",
      width: w,
      height: h,
      fps: 60,
    });
    if (appState?.phone?.connected) {
      if (appState?.phone?.settings?.resPreset !== "1440p") {
        await postJson("/api/phone/cmd", { action: "setResolution", value: "1440p" });
      }
      await postJson("/api/phone/cmd", { action: "setAutoQuality", value: true });
      await postJson("/api/phone/cmd", { action: "setFps", value: 60 });
    }
    toast(r.ok ? `已切换为 2K 超清模式（${w}×${h}@60fps，推荐 USB 或 Wi-Fi 6）` : (r.message || "切换失败"));
  });
  ui.openVbCableBtn.addEventListener("click", async () => {
    await postJson("/api/system/open_settings", { target: "vb_cable_url" });
    toast("已打开 VB-Cable 官网，也可直接运行项目目录的 install_vbcable.bat");
  });

  ui.switchPortraitBtn.addEventListener("click", async () => {
    const r = await postJson("/api/vcam", {
      action: "start",
      backend: ui.vcamBackendSelect.value || "obs",
      width: 720,
      height: 1280,
      fps: Number(ui.vcamFpsSelect.value) || 30,
    });
    toast(r.message || "已切换为竖屏 720×1280");
  });

  ui.fixBitrateBtn.addEventListener("click", async () => {
    await postJson("/api/phone/cmd", { action: "setResolution", value: "720p" });
    await postJson("/api/phone/cmd", { action: "setAutoQuality", value: true });
    toast("已通知手机切换 720p + 自动画质");
  });

  ui.gainSlider.addEventListener("input", () => {
    ui.gainVal.textContent = `${ui.gainSlider.value}%`;
  });
  ui.gainSlider.addEventListener("change", () => {
    postJson("/api/vaudio", { action: "settings", gain: Number(ui.gainSlider.value) / 100 });
  });

  ui.gateSlider.addEventListener("input", () => {
    const v = Number(ui.gateSlider.value);
    ui.gateVal.textContent = v <= -59 ? "关闭" : `${v} dB`;
  });
  ui.gateSlider.addEventListener("change", () => {
    postJson("/api/vaudio", { action: "settings", noise_gate_db: Number(ui.gateSlider.value) });
  });

  ui.jitterSlider.addEventListener("input", () => {
    ui.jitterVal.textContent = `${ui.jitterSlider.value} ms`;
  });
  ui.jitterSlider.addEventListener("change", () => {
    postJson("/api/vaudio", { action: "settings", jitter_ms: Number(ui.jitterSlider.value) });
  });

  ui.muteOutCheck.addEventListener("change", () => {
    postJson("/api/vaudio", { action: "settings", muted: ui.muteOutCheck.checked });
  });

  ui.monToggleBtn.addEventListener("click", async () => {
    if (appState?.vaudio?.monitor_running) {
      const r = await postJson("/api/vaudio", { action: "stop_monitor" });
      toast(r.message || "已关闭监听");
    } else {
      const r = await postJson("/api/vaudio", {
        action: "start_monitor",
        device_index: ui.monDeviceSelect.value,
      });
      toast(r.message || (r.ok ? "监听已开启" : "开启失败"));
    }
  });

  ui.monGainSlider.addEventListener("input", () => {
    ui.monGainVal.textContent = `${ui.monGainSlider.value}%`;
  });
  ui.monGainSlider.addEventListener("change", () => {
    postJson("/api/vaudio", { action: "settings", monitor_gain: Number(ui.monGainSlider.value) / 100 });
  });

  // Remote Phone Control
  const sendCmd = (action, value) => postJson("/api/phone/cmd", { action, value });
  ui.rmFlipCamBtn.addEventListener("click", () => sendCmd("switchCamera"));
  ui.rmVideoToggleBtn.addEventListener("click", () => sendCmd("setVideoEnabled", !appState?.phone?.video_active));
  ui.rmAudioToggleBtn.addEventListener("click", () => sendCmd("setAudioEnabled", !appState?.phone?.audio_active));
  ui.rmCameraSelect.addEventListener("change", () => sendCmd("selectCamera", ui.rmCameraSelect.value));
  ui.rmResSelect.addEventListener("change", () => sendCmd("setResolution", ui.rmResSelect.value));
  ui.rmFpsSelect.addEventListener("change", () => sendCmd("setFps", Number(ui.rmFpsSelect.value)));
  ui.rmQualitySlider.addEventListener("input", () => {
    ui.rmQualityVal.textContent = `${ui.rmQualitySlider.value}%`;
  });
  ui.rmQualitySlider.addEventListener("change", () => {
    if (ui.rmAutoQualityCheck) ui.rmAutoQualityCheck.checked = false;
    sendCmd("setQuality", Number(ui.rmQualitySlider.value));
  });
  if (ui.rmAutoQualityCheck) {
    ui.rmAutoQualityCheck.addEventListener("change", () => {
      sendCmd("setAutoQuality", ui.rmAutoQualityCheck.checked);
    });
  }
  ui.rmTorchBtn.addEventListener("click", () => sendCmd("setTorch", !appState?.phone?.capabilities?.torchOn));
  ui.rmZoomSlider.addEventListener("input", () => {
    ui.rmZoomVal.textContent = `${Number(ui.rmZoomSlider.value).toFixed(1)}×`;
    sendCmd("setZoom", Number(ui.rmZoomSlider.value));
  });
  const sendAudioProc = () =>
    sendCmd("setAudioProcessing", {
      aec: ui.rmAecCheck.checked,
      ns: ui.rmNsCheck.checked,
      agc: ui.rmAgcCheck.checked,
    });
  ui.rmAecCheck.addEventListener("change", sendAudioProc);
  ui.rmNsCheck.addEventListener("change", sendAudioProc);
  ui.rmAgcCheck.addEventListener("change", sendAudioProc);

  // Start
  fetch("/api/status")
    .then((r) => r.json())
    .then(applyState)
    .catch(() => {});
  connectViewerWs();
})();

(() => {
  "use strict";

  const PKT_VIDEO = 0x01;
  const PKT_AUDIO = 0x02;
  const HEADER_BYTES = 12;

  const RES_MAP = {
    "480p": { width: 854, height: 480 },
    "720p": { width: 1280, height: 720 },
    "1080p": { width: 1920, height: 1080 },
    "1440p": { width: 2560, height: 1440 },
  };

  const els = {
    preview: document.getElementById("preview"),
    videoOff: document.getElementById("videoOffPlaceholder"),
    setupOverlay: document.getElementById("setupOverlay"),
    liveHud: document.getElementById("liveHud"),
    deviceNameInput: document.getElementById("deviceNameInput"),
    pinInput: document.getElementById("pinInput"),
    initVideoToggle: document.getElementById("initVideoToggle"),
    initAudioToggle: document.getElementById("initAudioToggle"),
    initPresetRow: document.getElementById("initPresetRow"),
    setupError: document.getElementById("setupError"),
    connectBtn: document.getElementById("connectBtn"),
    liveStatusPill: document.getElementById("liveStatusPill"),
    liveStatusText: document.getElementById("liveStatusText"),
    liveStatsText: document.getElementById("liveStatsText"),
    dimBtn: document.getElementById("dimBtn"),
    settingsBtn: document.getElementById("settingsBtn"),
    disconnectBtn: document.getElementById("disconnectBtn"),
    vuFill: document.getElementById("vuFill"),
    toggleAudioBtn: document.getElementById("toggleAudioBtn"),
    toggleVideoBtn: document.getElementById("toggleVideoBtn"),
    flipCamBtn: document.getElementById("flipCamBtn"),
    torchBtn: document.getElementById("torchBtn"),
    settingsSheet: document.getElementById("settingsSheet"),
    closeSettingsBtn: document.getElementById("closeSettingsBtn"),
    videoDeviceSelect: document.getElementById("videoDeviceSelect"),
    audioDeviceSelect: document.getElementById("audioDeviceSelect"),
    resSelect: document.getElementById("resSelect"),
    fpsSelect: document.getElementById("fpsSelect"),
    qualityRange: document.getElementById("qualityRange"),
    qualityLabel: document.getElementById("qualityLabel"),
    autoQualityToggle: document.getElementById("autoQualityToggle"),
    zoomGroup: document.getElementById("zoomGroup"),
    zoomRange: document.getElementById("zoomRange"),
    zoomLabel: document.getElementById("zoomLabel"),
    mirrorToggle: document.getElementById("mirrorToggle"),
    wakeLockToggle: document.getElementById("wakeLockToggle"),
    aecToggle: document.getElementById("aecToggle"),
    nsToggle: document.getElementById("nsToggle"),
    agcToggle: document.getElementById("agcToggle"),
    dimOverlay: document.getElementById("dimOverlay"),
    toast: document.getElementById("toast"),
  };

  const state = {
    ws: null,
    audioWs: null,
    audioReconnectTimer: null,
    stream: null,
    audioCtx: null,
    audioNode: null,
    audioSource: null,
    audioMuteGain: null,
    audioWorkletUrl: null,
    wakeLock: null,
    connected: false,
    wantReconnect: false,
    reconnectTimer: null,
    videoEnabled: true,
    audioEnabled: true,
    facingMode: "environment",
    videoDeviceId: "",
    audioDeviceId: "",
    resPreset: "720p",
    targetFps: 30,
    quality: 0.78,
    autoQuality: true,
    mirror: false,
    wakeLockEnabled: true,
    aec: true,
    ns: true,
    agc: true,
    torchOn: false,
    torchSupported: false,
    zoomSupported: false,
    zoomMin: 1,
    zoomMax: 1,
    zoomStep: 0.1,
    zoomVal: 1,
    cameras: [],
    pin: "",
    deviceName: "",
    seq: 0,
    inFlight: 0,
    lastFrameSentAt: 0,
    lastAckAt: 0,
    captureTimer: null,
    rvfcHandle: null,
    lastCapturePerf: 0,
    sendingBlob: false,
    sendingBlobSince: 0,
    cmdQueue: Promise.resolve(),
    sentCount: 0,
    bytesSent: 0,
    statsTimer: null,
    lastFps: 0,
    lastKbps: 0,
    lastRttMs: null,
  };

  const captureCanvas = document.createElement("canvas");
  const captureCtx = captureCanvas.getContext("2d", { alpha: false });
  if (captureCtx) captureCtx.imageSmoothingQuality = "high";

  function detectDeviceName() {
    const ua = navigator.userAgent || "";
    if (/iPhone/i.test(ua)) return "iPhone";
    if (/iPad/i.test(ua)) return "iPad";
    const m = ua.match(/Android\s+[^;)]+;\s*([^;)]+?)(?:\s+Build\/|\))/i);
    if (m && m[1]) return m[1].trim().slice(0, 32);
    if (/Android/i.test(ua)) return "Android 手机";
    return "移动设备";
  }

  let toastTimer = null;
  function showToast(msg) {
    els.toast.textContent = msg;
    els.toast.classList.remove("hidden");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => els.toast.classList.add("hidden"), 2200);
  }

  function showSetupError(msg) {
    if (!msg) {
      els.setupError.classList.add("hidden");
      return;
    }
    els.setupError.textContent = msg;
    els.setupError.classList.remove("hidden");
  }

  function setStatus(label, mode = "live") {
    els.liveStatusText.textContent = label;
    const dot = els.liveStatusPill.querySelector(".dot");
    dot.className = "dot " + (mode === "live" ? "live" : mode === "err" ? "err" : "");
  }

  function packPacket(type, metaU16, tsMs, payloadBytes) {
    const buf = new ArrayBuffer(HEADER_BYTES + payloadBytes.byteLength);
    const dv = new DataView(buf);
    dv.setUint8(0, type);
    dv.setUint8(1, 0);
    dv.setUint16(2, metaU16 & 0xffff, true);
    dv.setFloat64(4, tsMs, true);
    new Uint8Array(buf, HEADER_BYTES).set(payloadBytes);
    return buf;
  }

  function sendJson(obj) {
    if (state.ws && state.ws.readyState === WebSocket.OPEN) {
      state.ws.send(JSON.stringify(obj));
    }
  }

  function pushMeta() {
    const vTrack = state.stream?.getVideoTracks()?.[0];
    const vSettings = vTrack?.getSettings ? vTrack.getSettings() : {};
    sendJson({
      type: "meta",
      videoActive: state.videoEnabled,
      audioActive: state.audioEnabled,
      fps: state.lastFps,
      rttMs: state.lastRttMs,
      width: vSettings.width || 0,
      height: vSettings.height || 0,
      cameras: state.cameras,
      capabilities: {
        torchSupported: state.torchSupported,
        torchOn: state.torchOn,
        zoomSupported: state.zoomSupported,
        zoomMin: state.zoomMin,
        zoomMax: state.zoomMax,
        zoomStep: state.zoomStep,
        zoomVal: state.zoomVal,
      },
      settings: {
        resPreset: state.resPreset,
        targetFps: state.targetFps,
        quality: Math.round(state.quality * 100),
        autoQuality: state.autoQuality,
        facingMode: state.facingMode,
        videoDeviceId: state.videoDeviceId,
        aec: state.aec,
        ns: state.ns,
        agc: state.agc,
      },
    });
  }

  // -------------------- Wake Lock --------------------
  async function syncWakeLock() {
    if (!("wakeLock" in navigator)) return;
    if (state.connected && state.wakeLockEnabled && document.visibilityState === "visible") {
      try {
        if (!state.wakeLock) {
          state.wakeLock = await navigator.wakeLock.request("screen");
          state.wakeLock.addEventListener("release", () => {
            state.wakeLock = null;
          });
        }
      } catch (_err) {
        // Ignore silently on unsupported browsers
      }
    } else if (state.wakeLock) {
      try {
        await state.wakeLock.release();
      } catch (_err) {}
      state.wakeLock = null;
    }
  }

  document.addEventListener("visibilitychange", () => {
    syncWakeLock();
  });

  // -------------------- Media Capture --------------------
  function getVideoConstraints() {
    const preset = RES_MAP[state.resPreset] || RES_MAP["720p"];
    const base = {
      width: { ideal: preset.width },
      height: { ideal: preset.height },
      frameRate: { ideal: state.targetFps, max: 120 },
    };
    if (state.videoDeviceId) {
      base.deviceId = { exact: state.videoDeviceId };
    } else {
      base.facingMode = { ideal: state.facingMode };
    }
    return base;
  }

  function getAudioConstraints() {
    const base = {
      echoCancellation: state.aec,
      noiseSuppression: state.ns,
      autoGainControl: state.agc,
      channelCount: 1,
      sampleRate: 48000,
    };
    if (state.audioDeviceId) {
      base.deviceId = { exact: state.audioDeviceId };
    }
    return base;
  }

  async function refreshDevices() {
    if (!navigator.mediaDevices?.enumerateDevices) return;
    const list = await navigator.mediaDevices.enumerateDevices();
    const videos = list.filter((d) => d.kind === "videoinput");
    const audios = list.filter((d) => d.kind === "audioinput");

    state.cameras = videos.map((d, i) => ({
      deviceId: d.deviceId,
      label: d.label || `摄像头 ${i + 1}`,
    }));

    els.videoDeviceSelect.innerHTML = "";
    state.cameras.forEach((c) => {
      const opt = document.createElement("option");
      opt.value = c.deviceId;
      opt.textContent = c.label;
      if (c.deviceId === state.videoDeviceId) opt.selected = true;
      els.videoDeviceSelect.appendChild(opt);
    });

    els.audioDeviceSelect.innerHTML = "";
    audios.forEach((a, i) => {
      const opt = document.createElement("option");
      opt.value = a.deviceId;
      opt.textContent = a.label || `麦克风 ${i + 1}`;
      if (a.deviceId === state.audioDeviceId) opt.selected = true;
      els.audioDeviceSelect.appendChild(opt);
    });
  }

  function inspectVideoCapabilities() {
    const track = state.stream?.getVideoTracks()?.[0];
    state.torchSupported = false;
    state.torchOn = false;
    state.zoomSupported = false;
    if (track?.getCapabilities) {
      try {
        const caps = track.getCapabilities();
        if (caps.torch) {
          state.torchSupported = true;
        }
        if (caps.zoom && typeof caps.zoom.max === "number" && caps.zoom.max > caps.zoom.min) {
          state.zoomSupported = true;
          state.zoomMin = caps.zoom.min;
          state.zoomMax = caps.zoom.max;
          state.zoomStep = caps.zoom.step || 0.1;
          state.zoomVal = track.getSettings?.().zoom || caps.zoom.min;
          els.zoomRange.min = String(state.zoomMin);
          els.zoomRange.max = String(state.zoomMax);
          els.zoomRange.step = String(state.zoomStep);
          els.zoomRange.value = String(state.zoomVal);
          els.zoomLabel.textContent = `${Number(state.zoomVal).toFixed(1)}×`;
        }
      } catch (_err) {}
    }
    els.torchBtn.classList.toggle("hidden", !state.torchSupported);
    els.torchBtn.classList.remove("torch-on");
    els.zoomGroup.classList.toggle("hidden", !state.zoomSupported);
  }

  function updateUiFlags() {
    els.preview.classList.toggle("mirror", state.mirror);
    els.mirrorToggle.checked = state.mirror;
    els.videoOff.classList.toggle("hidden", state.videoEnabled && !!state.stream?.getVideoTracks()?.length);
    els.toggleVideoBtn.classList.toggle("active", state.videoEnabled);
    els.toggleVideoBtn.classList.toggle("off", !state.videoEnabled);
    els.toggleAudioBtn.classList.toggle("active", state.audioEnabled);
    els.toggleAudioBtn.classList.toggle("off", !state.audioEnabled);
    els.resSelect.value = state.resPreset;
    els.fpsSelect.value = String(state.targetFps);
    els.qualityRange.value = String(Math.round(state.quality * 100));
    els.qualityLabel.textContent = `${Math.round(state.quality * 100)}%${state.autoQuality ? " (自动)" : ""}`;
    if (els.autoQualityToggle) els.autoQualityToggle.checked = state.autoQuality;
  }

  function stopAudioPipeline() {
    try { state.audioSource?.disconnect(); } catch (_e) {}
    try { state.audioNode?.disconnect(); } catch (_e) {}
    try { state.audioMuteGain?.disconnect(); } catch (_e) {}
    state.audioSource = null;
    state.audioNode = null;
    state.audioMuteGain = null;
    if (state.audioCtx) {
      try { state.audioCtx.close(); } catch (_e) {}
      state.audioCtx = null;
    }
    if (state.audioWorkletUrl) {
      URL.revokeObjectURL(state.audioWorkletUrl);
      state.audioWorkletUrl = null;
    }
    els.vuFill.style.width = "0%";
  }

  function handleAudioSamples(float32Chunk, sampleRate) {
    let sumSq = 0;
    const pcm = new Int16Array(float32Chunk.length);
    for (let i = 0; i < float32Chunk.length; i++) {
      const s = Math.max(-1, Math.min(1, float32Chunk[i]));
      sumSq += s * s;
      pcm[i] = s < 0 ? s * 32768 : s * 32767;
    }
    const rms = Math.sqrt(sumSq / Math.max(1, float32Chunk.length));
    const db = 20 * Math.log10(rms + 1e-6);
    const pct = Math.max(0, Math.min(100, ((db + 58) / 58) * 100));
    els.vuFill.style.width = `${state.audioEnabled ? pct : 0}%`;

    if (state.audioEnabled) {
      const targetWs = (state.audioWs && state.audioWs.readyState === WebSocket.OPEN) ? state.audioWs : state.ws;
      if (targetWs && targetWs.readyState === WebSocket.OPEN && targetWs.bufferedAmount < 64 * 1024) {
        const srU16 = Math.min(65535, Math.max(8000, Math.round(sampleRate || 48000)));
        const pkt = packPacket(PKT_AUDIO, srU16, Date.now(), new Uint8Array(pcm.buffer));
        targetWs.send(pkt);
        state.bytesSent += pkt.byteLength;
      }
    }
  }

  async function startAudioPipeline(mediaStream) {
    stopAudioPipeline();
    const audioTracks = mediaStream.getAudioTracks();
    if (!audioTracks.length) return;

    const AudioCtx = window.AudioContext || window.webkitAudioContext;
    if (!AudioCtx) return;
    let ctx;
    try {
      ctx = new AudioCtx({ sampleRate: 48000, latencyHint: "interactive" });
    } catch (_err) {
      ctx = new AudioCtx();
    }
    if (ctx.state === "suspended") {
      try { await ctx.resume(); } catch (_err) {}
    }
    state.audioCtx = ctx;
    const source = ctx.createMediaStreamSource(new MediaStream(audioTracks));
    state.audioSource = source;

    const muteGain = ctx.createGain();
    muteGain.gain.value = 0;
    muteGain.connect(ctx.destination);
    state.audioMuteGain = muteGain;

    const chunkTarget = Math.max(512, Math.round(ctx.sampleRate * 0.02)); // ~20ms packets

    if (ctx.audioWorklet) {
      try {
        const workletCode = `
          class PcmSenderProcessor extends AudioWorkletProcessor {
            constructor() {
              super();
              this.target = ${chunkTarget};
              this.buf = new Float32Array(this.target);
              this.pos = 0;
            }
            process(inputs) {
              const input = inputs[0];
              if (input && input[0]) {
                const ch = input[0];
                let i = 0;
                while (i < ch.length) {
                  const take = Math.min(ch.length - i, this.target - this.pos);
                  this.buf.set(ch.subarray(i, i + take), this.pos);
                  this.pos += take;
                  i += take;
                  if (this.pos >= this.target) {
                    const out = this.buf.slice(0);
                    this.port.postMessage(out, [out.buffer]);
                    this.pos = 0;
                  }
                }
              }
              return true;
            }
          }
          registerProcessor("pcm-sender", PcmSenderProcessor);
        `;
        const blob = new Blob([workletCode], { type: "application/javascript" });
        state.audioWorkletUrl = URL.createObjectURL(blob);
        await ctx.audioWorklet.addModule(state.audioWorkletUrl);
        const node = new AudioWorkletNode(ctx, "pcm-sender");
        node.port.onmessage = (ev) => {
          if (ev.data) handleAudioSamples(ev.data, ctx.sampleRate);
        };
        source.connect(node);
        node.connect(muteGain);
        state.audioNode = node;
        return;
      } catch (_err) {
        // Fallback below
      }
    }

    // Fallback for older browsers without AudioWorklet
    const sp = ctx.createScriptProcessor(1024, 1, 1);
    sp.onaudioprocess = (ev) => {
      handleAudioSamples(ev.inputBuffer.getChannelData(0), ctx.sampleRate);
    };
    source.connect(sp);
    sp.connect(muteGain);
    state.audioNode = sp;
  }

  function stopMediaTracks() {
    stopAudioPipeline();
    if (state.stream) {
      state.stream.getTracks().forEach((t) => t.stop());
      state.stream = null;
    }
    els.preview.srcObject = null;
  }

  async function openMediaStream() {
    if (!navigator.mediaDevices?.getUserMedia) {
      throw new Error("当前浏览器不支持摄像头/麦克风访问，请确认通过 HTTPS 打开，并使用 Chrome / Safari 最新版。");
    }
    stopMediaTracks();

    const wantVideo = state.videoEnabled;
    const wantAudio = state.audioEnabled;
    if (!wantVideo && !wantAudio) {
      updateUiFlags();
      return;
    }

    let media;
    try {
      media = await navigator.mediaDevices.getUserMedia({
        video: wantVideo ? getVideoConstraints() : false,
        audio: wantAudio ? getAudioConstraints() : false,
      });
    } catch (err) {
      // Fallback if exact deviceId failed after switching cameras
      if (state.videoDeviceId) {
        state.videoDeviceId = "";
        media = await navigator.mediaDevices.getUserMedia({
          video: wantVideo ? getVideoConstraints() : false,
          audio: wantAudio ? getAudioConstraints() : false,
        });
      } else {
        throw err;
      }
    }

    state.stream = media;
    els.preview.srcObject = media;
    try {
      await els.preview.play();
    } catch (_err) {}

    const vTrack = media.getVideoTracks()[0];
    if (vTrack?.getSettings) {
      const s = vTrack.getSettings();
      if (s.deviceId) state.videoDeviceId = s.deviceId;
      if (s.facingMode) {
        state.facingMode = s.facingMode;
        state.mirror = s.facingMode === "user";
      }
    }
    const aTrack = media.getAudioTracks()[0];
    if (aTrack?.getSettings && aTrack.getSettings().deviceId) {
      state.audioDeviceId = aTrack.getSettings().deviceId;
    }

    await refreshDevices();
    inspectVideoCapabilities();
    if (wantAudio) {
      await startAudioPipeline(media);
    }
    updateUiFlags();
    pushMeta();
  }

  // -------------------- Adaptive Video Sending (60fps Ready) --------------------
  function stopCaptureLoop() {
    if (state.captureTimer) {
      clearInterval(state.captureTimer);
      state.captureTimer = null;
    }
    if (state.rvfcHandle !== null && els.preview.cancelVideoFrameCallback) {
      try { els.preview.cancelVideoFrameCallback(state.rvfcHandle); } catch (_e) {}
      state.rvfcHandle = null;
    }
  }

  function tryEncodeAndSendFrame() {
    if (!state.connected || !state.videoEnabled) return;
    if (!state.ws || state.ws.readyState !== WebSocket.OPEN) return;
    if (els.preview.paused) {
      els.preview.play().catch(() => {});
    }
    const vw = els.preview.videoWidth;
    const vh = els.preview.videoHeight;
    if (!vw || !vh) return;

    const perfNow = performance.now();
    // Watchdog: never let a stalled canvas.toBlob freeze streaming forever on Android/iOS.
    if (state.sendingBlob) {
      if (perfNow - state.sendingBlobSince > 1200) {
        state.sendingBlob = false;
      } else {
        return;
      }
    }

    const minIntervalMs = (1000 / Math.max(10, state.targetFps)) * 0.85;
    if (perfNow - state.lastCapturePerf < minIntervalMs) return;

    const now = Date.now();
    if (state.inFlight > 0 && now - state.lastAckAt > 800) {
      state.inFlight = 0;
    }
    const maxInFlight = state.targetFps >= 90 ? 6 : state.targetFps >= 45 ? 4 : 3;
    const maxBuffered = state.targetFps >= 90 ? 1536 * 1024 : state.targetFps >= 45 ? 1024 * 1024 : 768 * 1024;
    if (state.inFlight >= maxInFlight || state.ws.bufferedAmount > maxBuffered) return;

    // Smart adaptive quality: climbs up to 88% on fast Wi-Fi 6 / USB wired; throttles only when congested!
    if (state.autoQuality) {
      const rtt = state.lastRttMs ?? 20;
      const qCap = state.targetFps >= 90 ? 0.80 : (rtt < 28 ? 0.88 : 0.82);
      if (rtt > 90 || state.ws.bufferedAmount > 420 * 1024) {
        state.quality = Math.max(0.46, +(state.quality - 0.04).toFixed(2));
      } else if (rtt < 42 && state.ws.bufferedAmount < 120 * 1024) {
        state.quality = Math.min(qCap, +(state.quality + 0.015).toFixed(2));
      }
      if (state.quality > qCap) state.quality = qCap;
      els.qualityRange.value = String(Math.round(state.quality * 100));
      els.qualityLabel.textContent = `${Math.round(state.quality * 100)}% (自动)`;
    }

    const preset = RES_MAP[state.resPreset] || RES_MAP["720p"];
    let outW = vw;
    let outH = vh;
    const maxEdge = Math.max(preset.width, preset.height);
    const srcMax = Math.max(vw, vh);
    if (srcMax > maxEdge) {
      const scale = maxEdge / srcMax;
      outW = Math.round(vw * scale);
      outH = Math.round(vh * scale);
    }

    if (captureCanvas.width !== outW || captureCanvas.height !== outH) {
      captureCanvas.width = outW;
      captureCanvas.height = outH;
    }
    captureCtx.drawImage(els.preview, 0, 0, outW, outH);
    state.lastCapturePerf = perfNow;

    state.sendingBlob = true;
    state.sendingBlobSince = perfNow;
    const encodeStart = perfNow;
    captureCanvas.toBlob(
      (blob) => {
        if (state.sendingBlobSince === encodeStart) {
          state.sendingBlob = false;
        }
        if (!blob || !state.ws || state.ws.readyState !== WebSocket.OPEN) return;
        blob.arrayBuffer().then((arr) => {
          if (!state.ws || state.ws.readyState !== WebSocket.OPEN) return;
          state.seq = (state.seq + 1) & 0xffff;
          const pkt = packPacket(PKT_VIDEO, state.seq, Date.now(), new Uint8Array(arr));
          state.inFlight += 1;
          state.lastFrameSentAt = Date.now();
          if (state.lastAckAt === 0) state.lastAckAt = state.lastFrameSentAt;
          state.ws.send(pkt);
          state.sentCount += 1;
          state.bytesSent += pkt.byteLength;
        }).catch(() => {});
      },
      "image/jpeg",
      state.quality
    );
  }

  function startCaptureLoop() {
    stopCaptureLoop();
    state.lastCapturePerf = 0;
    state.sendingBlob = false;
    state.inFlight = 0;

    // High-frequency fallback tick keeps high-refresh capture responsive even if rvfc pauses.
    if (typeof els.preview.requestVideoFrameCallback === "function") {
      const onVideoFrame = () => {
        if (!state.connected) return;
        tryEncodeAndSendFrame();
        state.rvfcHandle = els.preview.requestVideoFrameCallback(onVideoFrame);
      };
      state.rvfcHandle = els.preview.requestVideoFrameCallback(onVideoFrame);
      const tickMs = state.targetFps >= 90 ? 8 : state.targetFps >= 45 ? 14 : 25;
      state.captureTimer = setInterval(tryEncodeAndSendFrame, tickMs);
      return;
    }

    const intervalMs = Math.max(8, Math.round(1000 / Math.max(10, state.targetFps)));
    state.captureTimer = setInterval(tryEncodeAndSendFrame, intervalMs);
  }

  function startStatsTimer() {
    clearInterval(state.statsTimer);
    state.sentCount = 0;
    state.bytesSent = 0;
    state.statsTimer = setInterval(() => {
      state.lastFps = state.sentCount;
      state.lastKbps = Math.round((state.bytesSent * 8) / 1000);
      state.sentCount = 0;
      state.bytesSent = 0;
      const rttStr = state.lastRttMs != null ? `${Math.round(state.lastRttMs)} ms` : "-- ms";
      els.liveStatsText.textContent = `${state.lastFps} fps · ${rttStr} · ${state.lastKbps} kbps`;
      if (state.connected) pushMeta();
    }, 1000);
  }

  // -------------------- Remote Commands --------------------
  async function applyTorch(on) {
    const track = state.stream?.getVideoTracks()?.[0];
    if (!track || !state.torchSupported) return;
    try {
      await track.applyConstraints({ advanced: [{ torch: !!on }] });
      state.torchOn = !!on;
      els.torchBtn.classList.toggle("torch-on", state.torchOn);
      pushMeta();
    } catch (_err) {
      showToast("当前镜头不支持闪光灯");
    }
  }

  async function applyZoom(val) {
    const track = state.stream?.getVideoTracks()?.[0];
    if (!track || !state.zoomSupported) return;
    const clamped = Math.max(state.zoomMin, Math.min(state.zoomMax, Number(val)));
    try {
      await track.applyConstraints({ advanced: [{ zoom: clamped }] });
      state.zoomVal = clamped;
      els.zoomRange.value = String(clamped);
      els.zoomLabel.textContent = `${clamped.toFixed(1)}×`;
      pushMeta();
    } catch (_err) {}
  }

  async function switchFacingMode() {
    state.videoDeviceId = "";
    state.facingMode = state.facingMode === "user" ? "environment" : "user";
    state.mirror = state.facingMode === "user";
    await openMediaStream();
    showToast(state.facingMode === "user" ? "已切换至前置摄像头" : "已切换至后置摄像头");
  }

  async function handleRemoteCmd(msg) {
    const action = msg.action;
    const value = msg.value;
    try {
      if (action === "switchCamera") {
        await switchFacingMode();
      } else if (action === "selectCamera" && value) {
        state.videoDeviceId = String(value);
        state.videoEnabled = true;
        await openMediaStream();
      } else if (action === "setVideoEnabled") {
        state.videoEnabled = !!value;
        if (state.videoEnabled && !state.stream?.getVideoTracks()?.length) {
          await openMediaStream();
        } else {
          state.stream?.getVideoTracks().forEach((t) => (t.enabled = state.videoEnabled));
          updateUiFlags();
          pushMeta();
        }
      } else if (action === "setAudioEnabled") {
        state.audioEnabled = !!value;
        if (state.audioEnabled && !state.stream?.getAudioTracks()?.length) {
          await openMediaStream();
        } else {
          state.stream?.getAudioTracks().forEach((t) => (t.enabled = state.audioEnabled));
          updateUiFlags();
          pushMeta();
        }
      } else if (action === "setResolution" && RES_MAP[value]) {
        if (state.resPreset !== value || !state.stream?.getVideoTracks()?.length) {
          state.resPreset = value;
          await openMediaStream();
          startCaptureLoop();
          showToast(`已切换分辨率：${value}`);
        }
      } else if (action === "setFps") {
        state.targetFps = Math.max(10, Math.min(120, Number(value) || 30));
        // Re-request camera track frame rate constraint if supported.
        const vTrack = state.stream?.getVideoTracks()?.[0];
        if (vTrack?.applyConstraints) {
          try {
            await vTrack.applyConstraints({ frameRate: { ideal: state.targetFps, max: 120 } });
          } catch (_e) {}
        }
        startCaptureLoop();
        updateUiFlags();
        pushMeta();
        showToast(`目标帧率已切换为 ${state.targetFps} fps`);
      } else if (action === "setQuality") {
        state.autoQuality = false;
        state.quality = Math.max(0.45, Math.min(0.98, (Number(value) || 80) / 100));
        updateUiFlags();
        pushMeta();
      } else if (action === "setAutoQuality") {
        state.autoQuality = !!value;
        if (state.autoQuality && state.quality > 0.88) state.quality = 0.80;
        updateUiFlags();
        pushMeta();
      } else if (action === "setTorch") {
        await applyTorch(!!value);
      } else if (action === "setZoom") {
        await applyZoom(value);
      } else if (action === "setAudioProcessing" && value && typeof value === "object") {
        if ("aec" in value) state.aec = !!value.aec;
        if ("ns" in value) state.ns = !!value.ns;
        if ("agc" in value) state.agc = !!value.agc;
        els.aecToggle.checked = state.aec;
        els.nsToggle.checked = state.ns;
        els.agcToggle.checked = state.agc;
        await openMediaStream();
      }
    } catch (err) {
      showToast("远控指令执行失败");
      console.warn(err);
    }
  }

  // -------------------- WebSocket Session --------------------
  function openAudioWebSocket() {
    clearTimeout(state.audioReconnectTimer);
    if (!state.wantReconnect) return;
    const proto = location.protocol === "https:" ? "wss:" : "ws:";
    const aws = new WebSocket(`${proto}//${location.host}/ws/phone/audio`);
    aws.binaryType = "arraybuffer";
    state.audioWs = aws;

    aws.onopen = () => {
      aws.send(JSON.stringify({ type: "auth", pin: state.pin }));
    };

    aws.onclose = () => {
      if (state.audioWs === aws) state.audioWs = null;
      if (state.wantReconnect) {
        state.audioReconnectTimer = setTimeout(openAudioWebSocket, 2200);
      }
    };
  }

  function openWebSocket() {
    clearTimeout(state.reconnectTimer);
    const proto = location.protocol === "https:" ? "wss:" : "ws:";
    const ws = new WebSocket(`${proto}//${location.host}/ws/phone`);
    ws.binaryType = "arraybuffer";
    state.ws = ws;

    ws.onopen = () => {
      setStatus("正在配对...", "warn");
      sendJson({
        type: "auth",
        pin: state.pin,
        deviceName: state.deviceName,
      });
    };

    ws.onmessage = (ev) => {
      if (typeof ev.data !== "string") return;
      let msg;
      try {
        msg = JSON.parse(ev.data);
      } catch (_e) {
        return;
      }
      if (msg.type === "auth_ok") {
        state.connected = true;
        state.inFlight = 0;
        els.setupOverlay.classList.add("hidden");
        els.liveHud.classList.remove("hidden");
        setStatus("正在传输", "live");
        syncWakeLock();
        pushMeta();
        openAudioWebSocket();
        startCaptureLoop();
        startStatsTimer();
        showToast("已连接到电脑");
      } else if (msg.type === "auth_err") {
        state.wantReconnect = false;
        state.connected = false;
        stopAll(false);
        showSetupError(msg.reason || "配对码错误");
      } else if (msg.type === "vack") {
        state.inFlight = Math.max(0, state.inFlight - 1);
        state.lastAckAt = Date.now();
        if (typeof msg.ts === "number") {
          const rtt = Date.now() - msg.ts;
          if (rtt >= 0 && rtt < 5000) state.lastRttMs = rtt;
        }
        // Kick next frame immediately on ACK for zero idle gap and max smoothness.
        tryEncodeAndSendFrame();
      } else if (msg.type === "ping") {
        sendJson({ type: "pong", ts: msg.ts });
      } else if (msg.type === "cmd") {
        // Serialize remote commands so resolution/fps changes never race on camera tracks.
        state.cmdQueue = state.cmdQueue.then(() => handleRemoteCmd(msg)).catch(() => {});
      } else if (msg.type === "kicked") {
        state.wantReconnect = false;
        stopAll(false);
        showSetupError(msg.reason || "连接已被电脑端断开");
      }
    };

    ws.onclose = () => {
      state.connected = false;
      stopCaptureLoop();
      clearInterval(state.statsTimer);
      if (state.wantReconnect) {
        setStatus("正在重连...", "warn");
        state.reconnectTimer = setTimeout(openWebSocket, 1800);
      } else {
        setStatus("已断开", "err");
      }
    };

    ws.onerror = () => {
      setStatus("连接异常", "err");
    };
  }

  function stopAll(keepSetupHidden = false) {
    state.wantReconnect = false;
    state.connected = false;
    clearTimeout(state.reconnectTimer);
    clearTimeout(state.audioReconnectTimer);
    stopCaptureLoop();
    clearInterval(state.statsTimer);
    if (state.audioWs) {
      try { state.audioWs.close(); } catch (_e) {}
      state.audioWs = null;
    }
    if (state.ws) {
      try { state.ws.close(); } catch (_e) {}
      state.ws = null;
    }
    stopMediaTracks();
    syncWakeLock();
    els.dimOverlay.classList.add("hidden");
    els.settingsSheet.classList.add("hidden");
    if (!keepSetupHidden) {
      els.liveHud.classList.add("hidden");
      els.setupOverlay.classList.remove("hidden");
    }
  }

  async function startSession() {
    showSetupError("");
    const pin = (els.pinInput.value || "").replace(/\D/g, "").slice(0, 6);
    if (pin.length !== 6) {
      showSetupError("请输入电脑端显示的 6 位数字配对码");
      return;
    }
    if (!state.videoEnabled && !state.audioEnabled) {
      showSetupError("请至少开启「摄像头」或「麦克风」中的一项");
      return;
    }
    state.pin = pin;
    state.deviceName = (els.deviceNameInput.value || "").trim() || detectDeviceName();
    els.connectBtn.disabled = true;
    els.connectBtn.textContent = "正在申请权限...";
    try {
      await openMediaStream();
      state.wantReconnect = true;
      openWebSocket();
    } catch (err) {
      const msg = err?.name === "NotAllowedError"
        ? "权限被拒绝，请在浏览器地址栏允许访问摄像头和麦克风。"
        : err?.message || "无法启动摄像头或麦克风，请重试。";
      showSetupError(msg);
      stopMediaTracks();
    } finally {
      els.connectBtn.disabled = false;
      els.connectBtn.textContent = "开始连接并授权";
    }
  }

  // -------------------- Event Bindings --------------------
  els.initVideoToggle.addEventListener("click", () => {
    state.videoEnabled = !state.videoEnabled;
    els.initVideoToggle.classList.toggle("active", state.videoEnabled);
  });

  els.initAudioToggle.addEventListener("click", () => {
    state.audioEnabled = !state.audioEnabled;
    els.initAudioToggle.classList.toggle("active", state.audioEnabled);
  });

  els.initPresetRow.querySelectorAll("button").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.resPreset = btn.dataset.res;
      els.initPresetRow.querySelectorAll("button").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
    });
  });

  els.connectBtn.addEventListener("click", startSession);
  els.disconnectBtn.addEventListener("click", () => stopAll(false));

  els.toggleAudioBtn.addEventListener("click", async () => {
    state.audioEnabled = !state.audioEnabled;
    if (state.audioEnabled && !state.stream?.getAudioTracks()?.length) {
      try {
        await openMediaStream();
      } catch (_err) {
        state.audioEnabled = false;
        showToast("无法启用麦克风");
      }
    } else {
      state.stream?.getAudioTracks().forEach((t) => (t.enabled = state.audioEnabled));
    }
    updateUiFlags();
    pushMeta();
    showToast(state.audioEnabled ? "麦克风已开启" : "麦克风已静音");
  });

  els.toggleVideoBtn.addEventListener("click", async () => {
    state.videoEnabled = !state.videoEnabled;
    if (state.videoEnabled && !state.stream?.getVideoTracks()?.length) {
      try {
        await openMediaStream();
      } catch (_err) {
        state.videoEnabled = false;
        showToast("无法启用摄像头");
      }
    } else {
      state.stream?.getVideoTracks().forEach((t) => (t.enabled = state.videoEnabled));
    }
    updateUiFlags();
    pushMeta();
    showToast(state.videoEnabled ? "摄像头已恢复" : "摄像头已暂停");
  });

  els.flipCamBtn.addEventListener("click", async () => {
    try {
      await switchFacingMode();
    } catch (_err) {
      showToast("切换镜头失败");
    }
  });

  els.torchBtn.addEventListener("click", () => applyTorch(!state.torchOn));

  els.dimBtn.addEventListener("click", () => els.dimOverlay.classList.remove("hidden"));
  els.dimOverlay.addEventListener("click", () => els.dimOverlay.classList.add("hidden"));

  els.settingsBtn.addEventListener("click", () => els.settingsSheet.classList.remove("hidden"));
  els.closeSettingsBtn.addEventListener("click", () => els.settingsSheet.classList.add("hidden"));
  els.settingsSheet.addEventListener("click", (ev) => {
    if (ev.target === els.settingsSheet) els.settingsSheet.classList.add("hidden");
  });

  els.videoDeviceSelect.addEventListener("change", async () => {
    state.videoDeviceId = els.videoDeviceSelect.value;
    try { await openMediaStream(); } catch (_err) { showToast("切换摄像头失败"); }
  });

  els.audioDeviceSelect.addEventListener("change", async () => {
    state.audioDeviceId = els.audioDeviceSelect.value;
    try { await openMediaStream(); } catch (_err) { showToast("切换麦克风失败"); }
  });

  els.resSelect.addEventListener("change", async () => {
    state.resPreset = els.resSelect.value;
    try { await openMediaStream(); } catch (_err) { showToast("切换分辨率失败"); }
  });

  els.fpsSelect.addEventListener("change", async () => {
    state.targetFps = Math.max(10, Math.min(120, Number(els.fpsSelect.value) || 30));
    const vTrack = state.stream?.getVideoTracks()?.[0];
    if (vTrack?.applyConstraints) {
      try {
        await vTrack.applyConstraints({ frameRate: { ideal: state.targetFps, max: 120 } });
      } catch (_e) {}
    }
    startCaptureLoop();
    updateUiFlags();
    pushMeta();
  });

  els.qualityRange.addEventListener("input", () => {
    const val = Number(els.qualityRange.value);
    state.autoQuality = false;
    state.quality = val / 100;
    if (els.autoQualityToggle) els.autoQualityToggle.checked = false;
    els.qualityLabel.textContent = `${val}%`;
    pushMeta();
  });

  if (els.autoQualityToggle) {
    els.autoQualityToggle.addEventListener("change", () => {
      state.autoQuality = els.autoQualityToggle.checked;
      if (state.autoQuality && state.quality > 0.76) state.quality = 0.72;
      updateUiFlags();
      pushMeta();
    });
  }

  els.zoomRange.addEventListener("input", () => applyZoom(els.zoomRange.value));

  els.mirrorToggle.addEventListener("change", () => {
    state.mirror = els.mirrorToggle.checked;
    updateUiFlags();
  });

  els.wakeLockToggle.addEventListener("change", () => {
    state.wakeLockEnabled = els.wakeLockToggle.checked;
    syncWakeLock();
  });

  const onAudioProcChange = async () => {
    state.aec = els.aecToggle.checked;
    state.ns = els.nsToggle.checked;
    state.agc = els.agcToggle.checked;
    try { await openMediaStream(); } catch (_err) {}
  };
  els.aecToggle.addEventListener("change", onAudioProcChange);
  els.nsToggle.addEventListener("change", onAudioProcChange);
  els.agcToggle.addEventListener("change", onAudioProcChange);

  // -------------------- Init --------------------
  els.deviceNameInput.value = detectDeviceName();
  const params = new URLSearchParams(location.search);
  const urlPin = (params.get("pin") || "").replace(/\D/g, "").slice(0, 6);
  if (urlPin) els.pinInput.value = urlPin;
  state.mirror = false;
  updateUiFlags();
})();

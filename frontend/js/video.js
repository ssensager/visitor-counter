/**
 * Visitor Analytics — Video & Virtual Line Module
 * Built according to Modern Web Guidance:
 * - Pointer Events API (pointerdown/pointermove/pointerup + setPointerCapture)
 * - HiDPI (devicePixelRatio) buffer scaling for crisp 4K/Retina canvas rendering
 * - Clean, minimalist virtual line representation with smooth anti-aliased handles
 */

const VideoPlayer = (() => {
  // DOM Elements
  const el = {
    viewport: document.getElementById('video-viewport'),
    streamImage: document.getElementById('stream-image'),
    lineCanvas: document.getElementById('line-canvas'),
    emptyState: document.getElementById('video-empty-state'),
    emptyStateHint: document.getElementById('empty-state-hint'),
    completedOverlay: document.getElementById('video-completed-overlay'),
    streamInfo: document.getElementById('stream-info'),
    liveIndicator: document.getElementById('live-indicator'),
    lineIndicator: document.getElementById('line-indicator'),
    btnResetLine: document.getElementById('btn-reset-line'),
    btnFlipLine: document.getElementById('btn-flip-line'),
  };

  let ctx = null;
  let isCustomLine = false;
  let dpr = window.devicePixelRatio || 1;
  let videoResolution = { width: 0, height: 0 };
  let previewDataUrl = null;

  // Normalized line coordinates (from 0.0 to 1.0)
  let line = {
    p1: { x: 0.0, y: 0.5 },
    p2: { x: 1.0, y: 0.5 },
  };

  let isDragging = false;
  let dragPoint = null; // 'p1' | 'p2'

  /**
   * Initialize canvas and unified Pointer Events
   */
  function init() {
    if (!el.lineCanvas) return;
    ctx = el.lineCanvas.getContext('2d');

    resizeCanvas();
    window.addEventListener('resize', resizeCanvas);

    // Modern Pointer Events API (Unified Mouse, Touch & Stylus)
    el.lineCanvas.addEventListener('pointerdown', handlePointerDown);
    el.lineCanvas.addEventListener('pointermove', handlePointerMove);
    el.lineCanvas.addEventListener('pointerup', handlePointerUp);
    el.lineCanvas.addEventListener('pointercancel', handlePointerUp);

    if (el.btnResetLine) {
      el.btnResetLine.addEventListener('click', () => {
        resetLine();
        Dashboard.addLog('Виртуальная линия сброшена на центр', 'info');
      });
    }

    if (el.btnFlipLine) {
      el.btnFlipLine.addEventListener('click', () => {
        flipLine();
        Dashboard.addLog('Направление ВХОД ↔ ВЫХОД перевёрнуто', 'info');
      });
    }

    renderLine();
  }

  /**
   * Resize canvas buffer with devicePixelRatio for crisp rendering on Retina/HiDPI
   */
  function resizeCanvas() {
    if (!el.lineCanvas) return;
    dpr = window.devicePixelRatio || 1;
    const rect = el.lineCanvas.getBoundingClientRect();

    if (rect.width > 0 && rect.height > 0) {
      el.lineCanvas.width = Math.round(rect.width * dpr);
      el.lineCanvas.height = Math.round(rect.height * dpr);
      renderLine();
    }
  }

  /**
   * Reset line to default center horizontal
   */
  function resetLine() {
    line = {
      p1: { x: 0.0, y: 0.5 },
      p2: { x: 1.0, y: 0.5 },
    };
    isCustomLine = false;
    if (el.lineIndicator) {
      el.lineIndicator.textContent = 'Линия: по центру';
    }
    renderLine();
  }

  function flipLine() {
    const tmp = line.p1;
    line.p1 = line.p2;
    line.p2 = tmp;
    isCustomLine = true;
    if (el.lineIndicator) {
      el.lineIndicator.textContent = 'Линия: настроена';
    }
    renderLine();
  }

  /**
   * Render Virtual Line + clear IN (green) / OUT (red) directional zones on Canvas
   */
  function renderLine() {
    if (!ctx || !el.lineCanvas) return;
    const w = el.lineCanvas.width;
    const h = el.lineCanvas.height;

    ctx.clearRect(0, 0, w, h);

    const x1 = line.p1.x * w;
    const y1 = line.p1.y * h;
    const x2 = line.p2.x * w;
    const y2 = line.p2.y * h;

    const dx = x2 - x1;
    const dy = y2 - y1;
    const len = Math.hypot(dx, dy);

    ctx.save();

    const lineColor = isCustomLine ? '#38bdf8' : '#10b981';

    // 1. Semi-transparent IN / OUT directional strips matching ML cross-product math
    if (len > 10) {
      const nx = -dy / len; // normal pointing to side +1 (IN)
      const ny = dx / len;
      const zoneDepth = 26 * dpr;

      // Green IN zone (+normal)
      ctx.beginPath();
      ctx.moveTo(x1, y1);
      ctx.lineTo(x2, y2);
      ctx.lineTo(x2 + nx * zoneDepth, y2 + ny * zoneDepth);
      ctx.lineTo(x1 + nx * zoneDepth, y1 + ny * zoneDepth);
      ctx.closePath();
      ctx.fillStyle = 'rgba(16, 185, 129, 0.22)';
      ctx.fill();

      // Red OUT zone (-normal)
      ctx.beginPath();
      ctx.moveTo(x1, y1);
      ctx.lineTo(x2, y2);
      ctx.lineTo(x2 - nx * zoneDepth, y2 - ny * zoneDepth);
      ctx.lineTo(x1 - nx * zoneDepth, y1 - ny * zoneDepth);
      ctx.closePath();
      ctx.fillStyle = 'rgba(244, 63, 94, 0.18)';
      ctx.fill();
    }

    // 2. Crisp Dashed Line
    ctx.beginPath();
    ctx.moveTo(x1, y1);
    ctx.lineTo(x2, y2);
    ctx.strokeStyle = lineColor;
    ctx.lineWidth = 2.5 * dpr;
    ctx.setLineDash([7 * dpr, 5 * dpr]);
    ctx.stroke();
    ctx.setLineDash([]);

    // 3. Circular Endpoint Handles
    drawHandle(x1, y1, lineColor);
    drawHandle(x2, y2, lineColor);

    // 4. Directional IN / OUT badges
    if (len > 10) {
      const nx = -dy / len;
      const ny = dx / len;
      const midX = (x1 + x2) / 2;
      const midY = (y1 + y2) / 2;
      const offset = 22 * dpr;
      drawSideBadge(midX + nx * offset, midY + ny * offset, 'ВХОД (IN)', '#10b981');
      drawSideBadge(midX - nx * offset, midY - ny * offset, 'ВЫХОД (OUT)', '#f43f5e');
    }

    ctx.restore();
  }

  function drawHandle(x, y, color) {
    ctx.beginPath();
    ctx.arc(x, y, 7 * dpr, 0, Math.PI * 2);
    ctx.fillStyle = '#ffffff';
    ctx.fill();
    ctx.strokeStyle = color;
    ctx.lineWidth = 2.5 * dpr;
    ctx.stroke();
  }

  function drawSideBadge(x, y, text, accentColor) {
    ctx.save();
    const w = el.lineCanvas.width;
    const h = el.lineCanvas.height;
    const fontSize = Math.max(10 * dpr, 11);
    ctx.font = `600 ${fontSize}px -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif`;
    const textMetrics = ctx.measureText(text);
    const boxW = textMetrics.width + 14 * dpr;
    const boxH = 20 * dpr;

    const clampedX = Math.max(boxW / 2 + 4 * dpr, Math.min(w - boxW / 2 - 4 * dpr, x));
    const clampedY = Math.max(boxH / 2 + 4 * dpr, Math.min(h - boxH / 2 - 4 * dpr, y));

    ctx.fillStyle = 'rgba(9, 10, 12, 0.85)';
    ctx.strokeStyle = accentColor;
    ctx.lineWidth = 1.2 * dpr;

    ctx.beginPath();
    ctx.roundRect(clampedX - boxW / 2, clampedY - boxH / 2, boxW, boxH, 4 * dpr);
    ctx.fill();
    ctx.stroke();

    ctx.fillStyle = accentColor;
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText(text, clampedX, clampedY);
    ctx.restore();
  }

  /**
   * Pointer Events handling
   */
  function getPointerCoords(e) {
    const rect = el.lineCanvas.getBoundingClientRect();
    return {
      x: (e.clientX - rect.left) / rect.width,
      y: (e.clientY - rect.top) / rect.height,
    };
  }

  function handlePointerDown(e) {
    el.lineCanvas.setPointerCapture(e.pointerId);

    const coords = getPointerCoords(e);
    const rect = el.lineCanvas.getBoundingClientRect();
    const pixelDistP1 = Math.hypot((coords.x - line.p1.x) * rect.width, (coords.y - line.p1.y) * rect.height);
    const pixelDistP2 = Math.hypot((coords.x - line.p2.x) * rect.width, (coords.y - line.p2.y) * rect.height);

    isDragging = true;
    dragPoint = pixelDistP1 < pixelDistP2 ? 'p1' : 'p2';
    updateDrag(coords);
  }

  function handlePointerMove(e) {
    if (!isDragging) return;
    const coords = getPointerCoords(e);
    updateDrag(coords);
  }

  function handlePointerUp(e) {
    if (isDragging) {
      isDragging = false;
      dragPoint = null;
      try {
        el.lineCanvas.releasePointerCapture(e.pointerId);
      } catch (err) {}
    }
  }

  function updateDrag(coords) {
    const clampedX = Math.max(0, Math.min(1, coords.x));
    const clampedY = Math.max(0, Math.min(1, coords.y));

    if (dragPoint === 'p1') {
      line.p1 = { x: clampedX, y: clampedY };
    } else if (dragPoint === 'p2') {
      line.p2 = { x: clampedX, y: clampedY };
    }

    isCustomLine = true;
    if (el.lineIndicator) {
      el.lineIndicator.textContent = 'Линия: настроена';
    }
    renderLine();
  }

  /**
   * Store real video dimensions (pixels) so custom line coordinates match backend frames
   */
  function setVideoResolution(width, height) {
    const w = Number(width) || 0;
    const h = Number(height) || 0;
    if (w > 0 && h > 0) {
      videoResolution = { width: Math.round(w), height: Math.round(h) };
    }
  }

  /**
   * Get line coordinates scaled to target video resolution
   */
  function getLineCoordinates(actualWidth = null, actualHeight = null) {
    if (!isCustomLine) {
      return null;
    }
    const w = actualWidth || videoResolution.width || (el.streamImage && el.streamImage.naturalWidth) || 0;
    const h = actualHeight || videoResolution.height || (el.streamImage && el.streamImage.naturalHeight) || 0;
    if (w <= 0 || h <= 0) {
      return null;
    }
    return [
      [Math.round(line.p1.x * w), Math.round(line.p1.y * h)],
      [Math.round(line.p2.x * w), Math.round(line.p2.y * h)],
    ];
  }

  /**
   * Activate MJPEG stream display
   */
  function setStream(jobId) {
    if (!jobId) return;

    el.emptyState.classList.add('hidden');
    el.completedOverlay.classList.add('hidden');

    const streamUrl = `/api/video/stream/${encodeURIComponent(jobId)}?t=${Date.now()}`;
    el.streamImage.removeAttribute('src');
    el.streamImage.onload = () => {
      if (el.streamImage.naturalWidth > 0 && el.streamImage.naturalHeight > 0) {
        setVideoResolution(el.streamImage.naturalWidth, el.streamImage.naturalHeight);
      }
    };
    el.streamImage.src = streamUrl;
    el.streamImage.classList.remove('hidden');

    el.streamImage.onerror = () => {
      Dashboard.addLog('Ожидание подключения к видеопотоку MJPEG...', 'warning');
    };

    el.liveIndicator.classList.remove('hidden');
    el.streamInfo.textContent = `Прямой эфир - Задача ${jobId}`;

    resizeCanvas();
  }

  /**
   * Extract first frame from local File to show scene preview before starting analysis
   */
  function setPreviewFromFile(file) {
    previewDataUrl = null;
    videoResolution = { width: 0, height: 0 };
    if (!file) return;

    const probeVideo = document.createElement('video');
    const objectUrl = URL.createObjectURL(file);
    probeVideo.muted = true;
    probeVideo.playsInline = true;
    probeVideo.preload = 'auto';

    probeVideo.onloadeddata = () => {
      const vw = probeVideo.videoWidth;
      const vh = probeVideo.videoHeight;
      setVideoResolution(vw, vh);
      try {
        if (vw > 0 && vh > 0) {
          const off = document.createElement('canvas');
          off.width = vw;
          off.height = vh;
          off.getContext('2d').drawImage(probeVideo, 0, 0, vw, vh);
          previewDataUrl = off.toDataURL('image/jpeg', 0.85);
          showPreview();
        }
      } catch (err) {
        // Ignore preview errors for codecs unsupported by browser
      } finally {
        URL.revokeObjectURL(objectUrl);
      }
    };
    probeVideo.onerror = () => {
      URL.revokeObjectURL(objectUrl);
    };
    probeVideo.src = objectUrl;
  }

  function showPreview() {
    el.completedOverlay.classList.add('hidden');
    el.liveIndicator.classList.add('hidden');
    if (previewDataUrl) {
      el.streamImage.onload = null;
      el.streamImage.onerror = null;
      el.streamImage.src = previewDataUrl;
      el.streamImage.classList.remove('hidden');
      el.emptyState.classList.add('hidden');
      el.streamInfo.textContent = 'Превью кадра — настройте линию и нажмите «Запустить анализ»';
    } else {
      el.streamImage.src = '';
      el.streamImage.classList.add('hidden');
      el.emptyState.classList.remove('hidden');
      el.streamInfo.textContent = 'Готово к запуску';
    }
    resizeCanvas();
  }

  /**
   * Stop active stream display
   */
  function stopStream(reason = 'stopped') {
    el.streamImage.onload = null;
    el.streamImage.onerror = null;
    el.liveIndicator.classList.add('hidden');

    if (reason === 'completed') {
      el.completedOverlay.classList.remove('hidden');
      el.emptyState.classList.add('hidden');
      el.streamInfo.textContent = 'Обработка завершена';
    } else if (reason === 'stopped' && previewDataUrl) {
      showPreview();
      el.streamInfo.textContent = 'Поток остановлен — можно переставить линию и запустить заново';
    } else {
      el.streamImage.removeAttribute('src');
      el.streamImage.classList.add('hidden');
      el.completedOverlay.classList.add('hidden');
      el.emptyState.classList.remove('hidden');
      el.streamInfo.textContent = 'Поток остановлен';
    }
  }

  /**
   * Reset video player to empty initial state
   */
  function reset() {
    previewDataUrl = null;
    videoResolution = { width: 0, height: 0 };
    stopStream('reset');
    resetLine();
    el.emptyState.classList.remove('hidden');
    el.completedOverlay.classList.add('hidden');
    el.streamInfo.textContent = 'Ожидание запуска';
  }

  return {
    init,
    resizeCanvas,
    resetLine,
    flipLine,
    renderLine,
    setVideoResolution,
    setPreviewFromFile,
    showPreview,
    getLineCoordinates,
    setStream,
    stopStream,
    reset,
    getCanvas: () => el.lineCanvas,
    getViewport: () => el.viewport,
  };
})();

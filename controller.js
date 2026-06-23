
(function ($) {
  'use strict';

  // Relative path — works when served by Flask at http://localhost:5000
  // Falls back to localhost:5000 if opened directly as a file
  const API = (location.protocol === 'file:')
    ? 'http://localhost:5000/api'
    : '/api';

  /* ══════════════════════════════════════════════
     State
     ══════════════════════════════════════════════ */
  const STATE = {
    voiceModeActive: false,
    chatOpen: false,
    settingsOpen: false,
    learnOpen: false,
    siriWave: null,
    isListening: false,
    colorTheme: 'blue',
    particleEnabled: true,
    voiceEnabled: true,
    backendOnline: false,
    listenXHR: null,      // active XHR for cancel support
    isSpeaking: false,
    continuousListen: false,     // always-on listen mode
    newsGuardOpen: false,
    automationOpen: false,
    messagingOpen: false,
    scheduledMsgs: [],
    emailOpen: false,
    schedulerOpen: false,
    taskQueue: [], // {id, type, target, body, time, status}
  };

  /* ══════════════════════════════════════════════
     Color Themes
     ══════════════════════════════════════════════ */
  const THEMES = {
    blue: { neon: '#00d4ff', r: 0, g: 212, b: 255 },
    green: { neon: '#00ff88', r: 0, g: 255, b: 136 },
    purple: { neon: '#bf00ff', r: 191, g: 0, b: 255 },
    orange: { neon: '#ff8c00', r: 255, g: 140, b: 0 },
  };

  function applyTheme(name) {
    const t = THEMES[name] || THEMES.blue;
    const root = document.documentElement;
    root.style.setProperty('--neon', t.neon);
    root.style.setProperty('--neon-dim', `rgba(${t.r},${t.g},${t.b},0.15)`);
    root.style.setProperty('--neon-glow', `0 0 8px ${t.neon}, 0 0 20px ${t.neon}, 0 0 40px ${t.neon}`);
    root.style.setProperty('--neon-text-glow', `0 0 6px ${t.neon}, 0 0 14px ${t.neon}`);
    root.style.setProperty('--border', `rgba(${t.r},${t.g},${t.b},0.35)`);
    if (window.ParticleGlobe) ParticleGlobe.setColor(t.r, t.g, t.b);
    $('.color-pick').removeClass('active');
    $(`.color-pick[data-color="${name}"]`).addClass('active');
    STATE.colorTheme = name;
  }

  /* ══════════════════════════════════════════════
     Backend Health Check
     ══════════════════════════════════════════════ */
  function checkBackend() {
    $.ajax({
      url: `${API}/health`,
      method: 'GET',
      timeout: 2500,
      success(res) {
        STATE.backendOnline = true;
        updateBackendStatus(true, res.listening, res.learned_count || 0);
      },
      error() {
        STATE.backendOnline = false;
        updateBackendStatus(false, false, 0);
      }
    });
  }

  function updateBackendStatus(online, listening, learnedCount) {
    const $el = $('#backendStatus');
    if (!$el.length) return;
    if (!online) {
      $el.text('BACKEND: OFFLINE').css({ color: '#ff4466', textShadow: '0 0 8px #ff4466' });
    } else if (listening) {
      $el.text('BACKEND: LISTENING').css({ color: '#ffaa00', textShadow: '0 0 8px #ffaa00' });
    } else {
      const label = learnedCount > 0 ? `BACKEND: ONLINE \u00b7 ${learnedCount} LEARNED` : 'BACKEND: ONLINE';
      $el.text(label).css({ color: '#00ff88', textShadow: '0 0 8px #00ff88' });
    }
  }

  /* ══════════════════════════════════════════════
     SiriWave
     ══════════════════════════════════════════════ */
  function initSiriWave() {
    try {
      if (typeof SiriWave === 'undefined') return;
      const canvas = document.getElementById('siriCanvas');
      if (!canvas) return;
      STATE.siriWave = new SiriWave({
        container: canvas.parentElement,
        canvas,
        style: 'ios9',
        amplitude: 1.2,
        speed: 0.09,
        color: THEMES[STATE.colorTheme].neon,
        autostart: false,
        width: Math.min(500, window.innerWidth * 0.9),
        height: 80,
      });
    } catch (e) { console.warn('SiriWave init failed:', e); }
  }

  /* ══════════════════════════════════════════════
     Voice Mode — calls Python /api/listen
     ══════════════════════════════════════════════ */
  function enterVoiceMode() {
    if (STATE.isListening) return;   // prevent double-click

    STATE.voiceModeActive = true;
    // In continuous mode, keep main UI visible so user can still see chat
    if (!STATE.continuousListen) {
      $('#mainCenter').addClass('hidden');
      $('#inputSection').addClass('hidden');
      $('#quickChips').addClass('hidden');
      $('#voiceMode').removeClass('hidden');
    }
    $('#micBtn').addClass('mic-active');
    if (STATE.continuousListen) {
      // Show just a small overlay status, not the full voice screen
      setVoiceStatus('\uD83C\uDF99  Listening...');
    } else {
      $('#voiceMode').removeClass('hidden');
      setVoiceStatus('\uD83C\uDF99  Speak now, Boss...');
    }
    if (STATE.siriWave) STATE.siriWave.start();

    callPythonListen();
  }

  function exitVoiceMode() {
    STATE.voiceModeActive = false;
    STATE.isListening = false;

    // Cancel in-flight listen request
    if (STATE.listenXHR) {
      STATE.listenXHR.abort();
      STATE.listenXHR = null;
    }

    if (STATE.siriWave) STATE.siriWave.stop();
    $('#voiceMode').addClass('hidden');
    // Restore main UI only when not in continuous mode
    if (!STATE.continuousListen) {
      $('#mainCenter').removeClass('hidden');
      $('#inputSection').removeClass('hidden');
      $('#quickChips').removeClass('hidden');
    }
    $('#micBtn').removeClass('mic-active');

    // If continuous mode is still on, restart listening after a short pause
    if (STATE.continuousListen) {
      setTimeout(() => {
        if (STATE.continuousListen && !STATE.isListening) enterVoiceMode();
      }, 1500);
    }
  }

  /* ══════════════════════════════════════════════
     Continuous Listen Mode
     ══════════════════════════════════════════════ */
  function toggleContinuousListen() {
    STATE.continuousListen = !STATE.continuousListen;
    const $btn = $('#continuousBtn');
    if (STATE.continuousListen) {
      $btn.addClass('continuous-active');
      $btn.attr('title', 'Continuous Listening ON — click to stop');
      // Show a floating indicator
      showContinuousIndicator(true);
      // Start listening immediately
      if (!STATE.isListening) enterVoiceMode();
    } else {
      $btn.removeClass('continuous-active');
      $btn.attr('title', 'Enable Continuous Listening');
      showContinuousIndicator(false);
      // Stop current listen cycle
      if (STATE.voiceModeActive) exitVoiceMode();
    }
  }

  function showContinuousIndicator(on) {
    $('#continuousIndicator').remove();
    if (!on) return;
    const $ind = $('<div id="continuousIndicator"></div>').css({
      position: 'fixed', top: '62px', left: '50%',
      transform: 'translateX(-50%)',
      background: 'rgba(0,10,20,0.9)',
      border: '1px solid #00ff88',
      borderRadius: '20px', padding: '5px 18px',
      color: '#00ff88', fontFamily: 'var(--font-hud)',
      fontSize: '0.68rem', letterSpacing: '2px',
      zIndex: 600, boxShadow: '0 0 10px #00ff88',
      animation: 'continuousPulse 1.5s ease-in-out infinite',
    });
    $ind.html('<i class="fas fa-circle" style="font-size:0.5rem;margin-right:6px;"></i> ALWAYS LISTENING');
    $('body').append($ind);
  }

  function setVoiceStatus(text) { $('#voiceStatus').text(text); }

  function callPythonListen() {
    if (!STATE.backendOnline) {
      setVoiceStatus('\u26a0\ufe0f  Backend offline. Start server.py first.');
      setTimeout(exitVoiceMode, 3000);
      return;
    }

    STATE.isListening = true;
    setVoiceStatus('\uD83C\uDF99  Listening… speak now, Boss!');
    if (STATE.siriWave) STATE.siriWave.setAmplitude(1.8);

    // Animate waveform
    let amp = 1.0;
    const waveAnim = setInterval(() => {
      if (!STATE.isListening) { clearInterval(waveAnim); return; }
      amp = 1.0 + Math.sin(Date.now() / 300) * 0.8;
      if (STATE.siriWave) STATE.siriWave.setAmplitude(amp);
    }, 100);

    // Use GET to avoid CORS preflight — timeout 35s to match backend
    STATE.listenXHR = $.ajax({
      url: API + '/listen',
      method: 'GET',
      timeout: 35000,
      success(res) {
        clearInterval(waveAnim);
        STATE.isListening = false;

        if (res.error) {
          // Show error briefly, then auto-retry so user doesn't need to tap mic again
          setVoiceStatus('\uD83D\uDD04  ' + res.error + ' Retrying…');
          setTimeout(() => {
            if (STATE.voiceModeActive) {
              setVoiceStatus('\uD83C\uDF99  Listening… speak now, Boss!');
              callPythonListen();
            }
          }, 1500);
          return;
        }

        if (res.text) {
          setVoiceStatus('\u2705  "' + res.text + '"');
          if (STATE.siriWave) STATE.siriWave.setAmplitude(0.5);
          setTimeout(function () {
            exitVoiceMode();
            handleUserMessage(res.text, true);
          }, 700);
        } else {
          // Nothing heard — auto-retry
          setVoiceStatus('\uD83C\uDF99  Didn\'t catch that — trying again…');
          setTimeout(() => {
            if (STATE.voiceModeActive) callPythonListen();
          }, 800);
        }
      },
      error(xhr, status, err) {
        clearInterval(waveAnim);
        STATE.isListening = false;
        if (status === 'abort') return;
        // On timeout, auto-retry instead of dropping out
        if (status === 'timeout') {
          setVoiceStatus('\uD83C\uDF99  Still listening… speak clearly near the mic.');
          setTimeout(() => {
            if (STATE.voiceModeActive) callPythonListen();
          }, 500);
          return;
        }
        setVoiceStatus('\u26a0\ufe0f  Could not connect: ' + (err || status));
        setTimeout(exitVoiceMode, 3000);
      },
    });
  }

  /* ══════════════════════════════════════════════
     Chat
     ══════════════════════════════════════════════ */
  function openChat() { STATE.chatOpen = true; $('#chatPanel').removeClass('hidden'); scrollChat(); }
  function closeChat() { STATE.chatOpen = false; $('#chatPanel').addClass('hidden'); }
  function scrollChat() {
    const el = document.getElementById('chatMessages');
    if (el) el.scrollTop = el.scrollHeight;
  }

  function addChatMessage(text, role) {
    const icon = role === 'assistant' ? '<i class="fas fa-robot" style="margin-right:6px;opacity:0.7;"></i>' : '';
    $('#chatMessages').append(`
      <div class="chat-msg ${role}">
        <div class="chat-bubble">${icon}${escapeHtml(String(text))}</div>
      </div>`);
    scrollChat();
  }

  function addImageBubble(base64Img, caption) {
    $('#chatMessages').append(`
      <div class="chat-msg assistant">
        <div class="chat-bubble emotion-result-bubble">
          <div class="emotion-label-text"><i class="fas fa-camera" style="margin-right:6px;"></i>${escapeHtml(caption)}</div>
          <img src="data:image/jpeg;base64,${base64Img}" class="emotion-snap" alt="Face"/>
        </div>
      </div>`);
    scrollChat();
  }

  function addTypingIndicator() {
    const id = 'typing-' + Date.now();
    $('#chatMessages').append(`
      <div class="chat-msg assistant" id="${id}">
        <div class="chat-bubble">
          <div class="typing-indicator"><span></span><span></span><span></span></div>
        </div>
      </div>`);
    scrollChat();
    return id;
  }

  function removeTypingIndicator(id) { $(`#${id}`).remove(); }

  /* ══════════════════════════════════════════════
     System Card
     ══════════════════════════════════════════════ */
  function addSystemCard(data) {
    const battery = data.battery_percent !== null
      ? `<div class="sys-item"><i class="fas fa-battery-half"></i> Battery: <b>${data.battery_percent}%</b> ${data.charging ? '⚡ Charging' : ''}</div>`
      : '';
    const cpuClass = data.cpu > 80 ? 'color:#ff4466' : data.cpu > 50 ? 'color:#ffaa00' : '';
    $('#chatMessages').append(`
      <div class="chat-msg assistant">
        <div class="chat-bubble sys-card">
          <div class="sys-title"><i class="fas fa-microchip"></i> System Status</div>
          <div class="sys-item"><i class="fas fa-tachometer-alt"></i> CPU: <b style="${cpuClass}">${data.cpu}%</b></div>
          <div class="sys-item"><i class="fas fa-memory"></i> RAM: <b>${data.ram_used}GB / ${data.ram_total}GB</b> (${data.ram_percent}%)</div>
          ${battery}
        </div>
      </div>`);
    scrollChat();
  }

  /* ══════════════════════════════════════════════
     Settings
     ══════════════════════════════════════════════ */
  function openSettings() { STATE.settingsOpen = true; $('#settingsPanel').removeClass('hidden'); }
  function closeSettings() { STATE.settingsOpen = false; $('#settingsPanel').addClass('hidden'); }

  /* ══════════════════════════════════════════════
     Main Command Handler → /api/command
     ══════════════════════════════════════════════ */
  function handleUserMessage(text, fromVoice) {
    // 🔥 AUTOMATION PRIORITY (ADD THIS BLOCK)
    const cmd = text.toLowerCase();

    if (
      cmd.includes("coding") ||
      cmd.includes("research") ||
      cmd.includes("entertainment") ||
      cmd.includes("clean") ||
      cmd.includes("cleanup")
    ) {
      let routine = null;

      if (cmd.includes("coding")) routine = "coding_setup";
      else if (cmd.includes("research")) routine = "research_mode";
      else if (cmd.includes("entertainment")) routine = "entertainment_mode";
      else if (cmd.includes("clean") || cmd.includes("cleanup")) routine = "system_cleanup";

      // Directly trigger automation (bypass AI)
      openAutomation();
      runAutomation(routine, text);

      addChatMessage(`JARVIS: Executing ${routine.replace("_", " ")}...`, 'assistant');

      return; // ⛔ STOP here (don’t go to chatbot)
    }
    if (!text || !text.trim()) return;

    // ── Detect "jarvis stop" / "stop" in voice input ──
    const stopPhrases = ['stop', 'jarvis stop', 'stop talking', 'be quiet', 'stop speaking'];
    if (stopPhrases.includes(text.toLowerCase().trim())) {
      stopJarvis();
      return;
    }

    addChatMessage(text, 'user');
    if (!STATE.chatOpen) openChat();

    $('#userInput').val('');
    toggleSendBtn(false);

    const typingId = addTypingIndicator();

    if (!STATE.backendOnline) {
      removeTypingIndicator(typingId);
      const reply = offlineFallback(text);
      addChatMessage(reply, 'assistant');
      return;
    }

    // Use GET with query param — never triggers CORS preflight
    // Works from BOTH file:// and http://localhost:5000
    $.ajax({
      url: API + '/command',
      method: 'GET',
      data: { q: text },
      timeout: 60000,
      success(res) {
        removeTypingIndicator(typingId);
        const action = res.action || 'none';
        const reply = res.reply || 'Done, Boss.';

        if (action === 'system_condition' && res.data) {
          addSystemCard(res.data);
        } else if (action === 'emotion_detect') {
          if (res.image) addImageBubble(res.image, reply);
          else addChatMessage(reply, 'assistant');
          showEmotionOverlay(res.label, res.confidence);
        } else if (action === 'open_email') {
          openEmail();
          if (res.data) {
            $('#emailTo').val(res.data.to || '');
            $('#emailSubject').val(res.data.subject || '');
          }
          addChatMessage(reply, 'assistant');
        } else if (res.type === 'automation' || action === 'run_automation') {
          openAutomation();
          runAutomation(res.routine, text);
          addChatMessage(reply, 'assistant');
        } else {
          addChatMessage(reply, 'assistant');
        }


        // ── Continuous mode: auto-restart listening after response ──
        if (STATE.continuousListen && action !== 'stop' && action !== 'farewell') {
          setTimeout(() => {
            if (STATE.continuousListen && !STATE.isListening) enterVoiceMode();
          }, 2500);  // 2.5s so TTS can start speaking before mic reopens
        }
      },
      error(xhr, status, errMsg) {
        removeTypingIndicator(typingId);
        let msg = 'Backend not responding.';
        if (xhr.responseJSON && xhr.responseJSON.reply) {
          msg = xhr.responseJSON.reply;
        } else if (status === 'timeout') {
          msg = 'Request timed out. Backend may be busy.';
        } else if (status === 'error' && xhr.status === 0) {
          msg = '🔴 CORS blocked. Open via http://localhost:5000 (not file://)';
        } else if (xhr.status) {
          msg = 'Server error ' + xhr.status + ': ' + errMsg;
        }
        addChatMessage(msg, 'assistant');
        if (xhr.status === 0 || status === 'error') {
          STATE.backendOnline = false;
          updateBackendStatus(false, false);
        }
      }
    });
  }

  /* ══════════════════════════════════════════════
     Emotion Overlay
     ══════════════════════════════════════════════ */
  function showEmotionOverlay(label, confidence) {
    if (!label) return;
    $('#emotionOverlay').remove();
    const emojis = { Happy: '😊', Sad: '😢', Angry: '😠', Surprise: '😲', Fear: '😨', Disgust: '🤢', Neutral: '😐' };
    const $o = $('<div id="emotionOverlay"></div>').css({
      position: 'fixed', bottom: '115px', left: '50%', transform: 'translateX(-50%)',
      background: 'rgba(0,10,20,0.92)', border: '1px solid var(--neon)',
      borderRadius: '12px', padding: '12px 26px',
      color: 'var(--neon)', fontFamily: 'var(--font-hud)',
      fontSize: '0.95rem', letterSpacing: '3px',
      textAlign: 'center', zIndex: 600, boxShadow: 'var(--neon-glow)',
    });
    $o.html(`${emojis[label] || '🤖'} Emotion: <b>${label}</b> (${confidence}%)`);
    $('body').append($o);
    setTimeout(() => $o.fadeOut(800, () => $o.remove()), 6000);
  }

  /* ══════════════════════════════════════════════
     Stop Jarvis Speaking
     ══════════════════════════════════════════════ */
  function stopJarvis() {
    $.ajax({
      url: `${API}/stop`,
      method: 'GET',
      success() {
        addChatMessage('Stopped, Boss.', 'assistant');
        if (!STATE.chatOpen) openChat();
      },
      error() {
        console.warn('[Stop] Could not reach backend.');
      }
    });
  }

  /* ══════════════════════════════════════════════
     Learn Panel
     ══════════════════════════════════════════════ */
  function openLearn() {
    STATE.learnOpen = true;
    $('#learnPanel').removeClass('hidden');
    loadLearnedList();
  }
  function closeLearn() {
    STATE.learnOpen = false;
    $('#learnPanel').addClass('hidden');
  }

  function loadLearnedList() {
    $.ajax({
      url: `${API}/learned`,
      method: 'GET',
      success(res) {
        const $list = $('#learnedList').empty();
        if (!res.items || res.items.length === 0) {
          $list.append('<div class="learn-empty">No learned entries yet. Teach Jarvis manually using the form above!</div>');
          return;
        }
        // Show newest first
        res.items.slice().reverse().forEach(function (item) {
          const shortA = escapeHtml((item.answer || '').substring(0, 180)) +
            (item.answer.length > 180 ? '...' : '');
          $list.append(`
            <div class="learned-item" data-id="${item.id}">
              <div class="learned-item-header">
                <div class="learned-q"><i class="fas fa-question-circle"></i> ${escapeHtml(item.question)}</div>
                <div class="learned-item-actions">
                  <button class="learn-edit-btn" title="Edit" onclick="JarvisController.editLearnedItem(${item.id},'${escapeJs(item.question)}','${escapeJs(item.answer)}')"><i class="fas fa-pen"></i></button>
                  <button class="learn-del-btn" title="Delete" onclick="JarvisController.deleteLearnedItem(${item.id})"><i class="fas fa-trash"></i></button>
                </div>
              </div>
              <div class="learned-a"><i class="fas fa-robot"></i> ${shortA}</div>
            </div>`);
        });
      }
    });
  }

  function escapeJs(str) {
    return String(str).replace(/\\/g, '\\\\').replace(/'/g, "\\'").replace(/"/g, '\\"').replace(/\n/g, '\\n');
  }

  function deleteLearnedItem(id) {
    if (!confirm('Delete this knowledge entry?')) return;
    $.ajax({
      url: `${API}/learn/delete`,
      method: 'POST',
      contentType: 'application/json',
      data: JSON.stringify({ id }),
      success() { loadLearnedList(); checkBackend(); },
      error() { alert('Failed to delete. Is backend online?'); }
    });
  }

  function editLearnedItem(id, question, answer) {
    // Fill the teach form with existing values for editing
    $('#learnQuestion').val(question);
    $('#learnAnswer').val(answer);
    $('#learnStatus').text('Editing entry #' + id + ' — change values and click Teach Jarvis.').css('color', '#ffaa00');
    // Swap submit to update mode
    $('#learnSubmitBtn').off('click').on('click', function () {
      const newQ = $('#learnQuestion').val().trim();
      const newA = $('#learnAnswer').val().trim();
      if (!newQ || !newA) {
        $('#learnStatus').text('Both fields required.').css('color', '#ff4466');
        return;
      }
      $('#learnStatus').text('Saving...').css('color', '#ffaa00');
      $.ajax({
        url: `${API}/learn/update`,
        method: 'POST',
        contentType: 'application/json',
        data: JSON.stringify({ id, question: newQ, answer: newA }),
        success(res) {
          $('#learnStatus').text('\u2705 Updated!').css('color', '#00ff88');
          $('#learnQuestion').val('');
          $('#learnAnswer').val('');
          // Restore normal submit mode
          $('#learnSubmitBtn').off('click').on('click', submitLearn);
          loadLearnedList();
          checkBackend();
        },
        error() {
          $('#learnStatus').text('Failed to update.').css('color', '#ff4466');
        }
      });
    });
    // Scroll to top of panel so user sees the form
    $('#learnPanel .learn-body').scrollTop(0);
  }

  function submitLearn() {
    const question = $('#learnQuestion').val().trim();
    const answer = $('#learnAnswer').val().trim();
    if (!question || !answer) {
      $('#learnStatus').text('Please fill in both fields.').css('color', '#ff4466');
      return;
    }
    $('#learnStatus').text('Teaching Jarvis...').css('color', '#ffaa00');
    $.ajax({
      url: `${API}/learn`,
      method: 'POST',
      contentType: 'application/json',
      data: JSON.stringify({ question, answer }),
      success(res) {
        $('#learnStatus').text('\u2705 ' + res.reply).css('color', '#00ff88');
        $('#learnQuestion').val('');
        $('#learnAnswer').val('');
        loadLearnedList();
        checkBackend();
      },
      error() {
        $('#learnStatus').text('Failed to save. Is backend online?').css('color', '#ff4466');
      }
    });
  }

  /* ══════════════════════════════════════════════
     News Guard Logic
     ══════════════════════════════════════════════ */
  function openNewsGuard() {
    STATE.newsGuardOpen = true;
    $('#newsGuardPanel').removeClass('hidden');
    $('#newsUrl').val('');
    $('#newsText').val('');
    $('#newsResultArea').addClass('hidden');
  }

  function closeNewsGuard() {
    STATE.newsGuardOpen = false;
    $('#newsGuardPanel').addClass('hidden');
  }

  function verifyNews() {
    const url = $('#newsUrl').val().trim();
    const text = $('#newsText').val().trim();
    if (!url && !text) {
      alert('Please provide a URL or paste some text, Boss.');
      return;
    }
    $('#verifyNewsBtn').html('<i class="fas fa-spinner fa-spin"></i> SCANNING...').prop('disabled', true);
    $('#newsResultArea').addClass('hidden');
    $.ajax({
      url: API + '/detect-news',
      method: 'POST',
      contentType: 'application/json',
      data: JSON.stringify({ url, text }),
      success(res) { updateNewsUI(res); },
      error(xhr) { alert('Analysis failed: ' + (xhr.responseJSON?.error || 'Server Error')); },
      complete() { $('#verifyNewsBtn').html('<i class="fas fa-search"></i> START SCAN').prop('disabled', false); }
    });
  }

  function updateNewsUI(data) {
    $('#newsResultArea').removeClass('hidden');
    $('#newsTitle').text(data.title || 'Untitled Article');
    $('#newsExplanation').text(data.explanation || 'No explanation provided.');
    const score = Math.round(data.final_score || 0);
    $('#newsScore').text(score + '%');
    const offset = 283 - (283 * (score / 100));
    $('#newsGaugeFill').css('stroke-dashoffset', offset);
    const color = score > 80 ? '#00ff88' : score > 50 ? '#ffaa00' : '#ff4466';
    $('#newsGaugeFill').css('stroke', color);
    const $badge = $('#verdictBadge');
    $badge.removeClass('verdict-real verdict-fake verdict-suspicious');
    const v = data.verdict.toLowerCase();
    if (v.includes('real')) $badge.addClass('verdict-real').text('VERDICT: REAL');
    else if (v.includes('fake') || v.includes('satire')) $badge.addClass('verdict-fake').text('VERDICT: ' + data.verdict.toUpperCase());
    else $badge.addClass('verdict-suspicious').text('VERDICT: SUSPICIOUS');
    const $flags = $('#newsFlags').empty();
    if (data.red_flags && data.red_flags.length > 0) {
      data.red_flags.forEach(f => $flags.append(`<li>${escapeHtml(f)}</li>`));
    } else { $flags.append('<li>No major red flags detected.</li>'); }
    const $body = $('#newsGuardPanel .news-guard-body');
    $body.animate({ scrollTop: $body[0].scrollHeight }, 800);
  }

  /* ══════════════════════════════════════════════
     AI State Controller
     ══════════════════════════════════════════════ */
  function setAiState(state) {
    const $core = $('.ai-core');
    const $status = $('#hudHeader .hud-status');
    const $askText = $('#askText');

    // Reset states
    $core.removeClass('thinking processing');
    $status.text('ONLINE').css('color', '');

    if (state === 'thinking') {
      $core.addClass('thinking');
      $status.text('THINKING...').css('color', '#ffaa00');
      $askText.text('Analyzing Request...');
    } else if (state === 'processing') {
      $core.addClass('processing');
      $status.text('PROCESSING').css('color', '#00ff88');
      $askText.text('Executing Routine...');
    } else {
      $askText.text('Ask Me Anything');
    }
  }

  function simulateSystemScan(callback) {
    setAiState('thinking');
    logSystemEvent('Initiating deep system scan...', 'process');

    const steps = [
      'Scanning local environment...',
      'Verifying biometric permissions...',
      'Allocating neural resources...',
      'Handshake established with J.A.R.V.I.S Core.'
    ];

    let i = 0;
    const interval = setInterval(() => {
      if (i < steps.length) {
        logSystemEvent(steps[i], 'process');
        i++;
      } else {
        clearInterval(interval);
        setAiState('processing');
        callback();
      }
    }, 400);
  }
  function openAutomation() {
    STATE.automationOpen = true;
    $('#automationPanel').removeClass('hidden');
    $('#automationInput').val('');
    $('#automationLogs').html('<div class="log-entry system">System ready. Waiting for command...</div>');
  }

  function closeAutomation() {
    STATE.automationOpen = false;
    $('#automationPanel').addClass('hidden');
  }

  function runAutomation(routine = null, query = null) {
    if (!STATE.backendOnline) {
      addLog('Backend offline. Cannot execute automation.', 'error');
      return;
    }

    simulateSystemScan(() => {
      const data = {};
      if (routine) data.routine = routine;
      if (query) data.query = query;

      addLog('Initializing routine sequence...', 'process');
      logSystemEvent(`Automation routine started: ${routine || 'Custom'}`, 'process');
      $('#runAutomationBtn').html('<i class="fas fa-spinner fa-spin"></i>').prop('disabled', true);

      $.ajax({
        url: API + '/automation/run',
        method: 'POST',
        contentType: 'application/json',
        data: JSON.stringify(data),
        success(res) {
          if (res.success && res.tasks) {
            executeVisualTasks(res.tasks);
          } else {
            addLog('Routine failed to initialize.', 'error');
            setAiState('idle');
          }
        },
        error() {
          addLog('Error communicating with JARVIS core.', 'error');
          setAiState('idle');
        },
        complete() {
          $('#runAutomationBtn').html('<i class="fas fa-play"></i>').prop('disabled', false);
        }
      });
    });
  }

  function executeVisualTasks(tasks) {
    let delay = 0;
    tasks.forEach((task, index) => {
      setTimeout(() => {
        addLog(`${task.msg}`, 'process');
        logSystemEvent(`Executing Step ${index + 1}: ${task.name || 'Task'}`, 'process');

        // Visual "DONE" after a brief simulated processing time
        setTimeout(() => {
          const $logs = $('#automationLogs');
          $logs.find('.log-entry').last().append(' <span style="color:#00ff88;font-weight:bold;">DONE</span>');
          if (index === tasks.length - 1) {
            addLog('Routine execution completed successfully.', 'success');
            logSystemEvent(`Routine completed: ${tasks.length} steps optimized.`, 'success');
            JarvisController.speak("Routine execution complete, Boss.");
            setAiState('idle');
          }
        }, 800);
      }, delay);
      delay += 1500; // staggered execution simulation
    });
  }

  function addLog(msg, type) {
    const $logs = $('#automationLogs');
    $logs.append(`<div class="log-entry ${type}"><i class="fas fa-angle-right"></i> ${msg}</div>`);
    $logs.scrollTop($logs[0].scrollHeight);
  }

  /* ══════════════════════════════════════════════
     Messaging Module (Updated)
     ══════════════════════════════════════════════ */
  function sanitizePhone(num) {
    const clean = String(num).replace(/\D/g, '');
    if (!clean || clean.length < 10) return null;
    // Default to 91 (India) if exactly 10 digits are provided
    return clean.length === 10 ? '91' + clean : clean;
  }

  function loadContacts() {
    const contacts = JSON.parse(localStorage.getItem("jarvis_contacts")) || [];
    const $select = $('#contactSelect');
    $select.find('.dynamic-contact').remove();

    contacts.forEach(c => {
      const $opt = $('<option></option>')
        .val(c.phone)
        .text(c.name)
        .addClass('dynamic-contact')
        .attr('data-name', c.name);
      $select.append($opt);
    });
  }

  function saveContact() {
    const name = $('#newContactName').val().trim();
    const phone = $('#newContactPhone').val().trim();

    if (!name || !phone) {
      alert("Boss, I need both a name and a phone number to save a contact.");
      return;
    }

    const contacts = JSON.parse(localStorage.getItem("jarvis_contacts")) || [];
    contacts.push({ name, phone });
    localStorage.setItem("jarvis_contacts", JSON.stringify(contacts));

    $('#newContactName').val('');
    $('#newContactPhone').val('');
    loadContacts();
    logSystemEvent(`Contact "${name}" saved to local database.`, 'success');
  }

  function deleteContact() {
    const phone = $('#contactSelect').val();
    if (!phone || phone === 'custom') return;

    const contacts = JSON.parse(localStorage.getItem("jarvis_contacts")) || [];
    const filtered = contacts.filter(c => c.phone !== phone);
    
    if (confirm(`Boss, are you sure you want to remove this contact?`)) {
      localStorage.setItem("jarvis_contacts", JSON.stringify(filtered));
      loadContacts();
      logSystemEvent(`Contact purged from database.`, 'process');
      $('#deleteContactBtn').addClass('hidden');
    }
  }

  function openMessaging() {
    STATE.messagingOpen = true;
    $('#messagingPanel').removeClass('hidden');
    loadContacts();
    renderScheduledList();
  }

  function closeMessaging() {
    STATE.messagingOpen = false;
    $('#messagingPanel').addClass('hidden');
  }

  function sendInstantMessage() {
    const contact = $('#contactSelect').val();
    const custom = $('#customNumber').val().trim();
    const body = $('#messageBody').val().trim();
    const rawPhone = contact === 'custom' ? custom : contact;

    if (!rawPhone || !body) {
      alert('Please specify both contact and message, Boss.');
      return;
    }

    const phone = sanitizePhone(rawPhone);
    if (!phone) {
      alert('Error: Invalid phone number. Please ensure it has at least 10 digits.');
      logSystemEvent(`WhatsApp Error: Invalid number [${rawPhone}]`, 'error');
      return;
    }

    const contactName = $('#contactSelect option:selected').data('name') || phone;
    const encodedMsg = encodeURIComponent(body);
    const waUrl = `https://wa.me/${phone}?text=${encodedMsg}`;

    addChatMessage(`[WhatsApp to ${contactName}]: ${body}`, 'user');
    logSystemEvent(`Launching WhatsApp for ${contactName}...`, 'process');
    if (!STATE.chatOpen) openChat();

    window.open(waUrl, "_blank");
    
    setTimeout(() => {
      addChatMessage(`JARVIS: Message session opened for ${contactName}.`, 'assistant');
      logSystemEvent(`WhatsApp session active for ${contactName}.`, 'success');
      JarvisController.speak(`WhatsApp session active for ${contactName}, Boss.`);
    }, 1000);

    addTaskToQueue('whatsapp', contactName, body, 'Instant', 'completed', phone);
    $('#messageBody').val('');
  }

  function scheduleMessage() {
    const contact = $('#contactSelect').val();
    const custom = $('#customNumber').val().trim();
    const body = $('#messageBody').val().trim();
    const timeVal = $('#scheduleTime').val();
    const rawPhone = contact === 'custom' ? custom : contact;

    if (!rawPhone || !body || !timeVal) {
      alert('Please fill in all fields to schedule a message, Boss.');
      return;
    }

    const phone = sanitizePhone(rawPhone);
    if (!phone) {
      alert('Error: Invalid phone number. Cannot schedule message.');
      return;
    }

    const schedDate = new Date(timeVal);
    if (schedDate <= new Date()) {
      alert('Scheduled time must be in the future, Boss.');
      return;
    }

    const contactName = $('#contactSelect option:selected').data('name') || phone;
    addTaskToQueue('whatsapp', contactName, body, timeVal, 'pending', phone);
    logSystemEvent(`Message scheduled for ${contactName} at ${new Date(timeVal).toLocaleTimeString()}`, 'process');

    addChatMessage(`JARVIS: Scheduled a message for ${contactName} at ${new Date(timeVal).toLocaleString()}.`, 'assistant');
    if (!STATE.chatOpen) openChat();

    $('#messageBody').val('');
    $('#scheduleTime').val('');
  }

  function renderScheduledList() {
    const $list = $('#scheduledMessagesList').empty();
    const msgs = STATE.taskQueue.filter(t => t.type === 'whatsapp');

    if (msgs.length === 0) {
      $list.append('<div class="msg-empty">No messages scheduled.</div>');
      return;
    }

    msgs.forEach(m => {
      const timeStr = m.time === 'Instant' ? 'Sent Just Now' : new Date(m.time).toLocaleString();
      let statusLabel = m.status;
      let actionBtn = '';

      if (m.status === 'ready') {
        statusLabel = 'Ready to Send';
        actionBtn = `<button class="send-now-btn" onclick="JarvisController.sendNow('${m.id}')" style="margin-top:8px; background:var(--neon); color:#000; border:none; padding:4px 12px; border-radius:4px; cursor:pointer; font-family:var(--font-hud); font-size:0.7rem;"><i class="fas fa-paper-plane"></i> SEND NOW</button>`;
      } else if (m.status === 'pending') {
        statusLabel = 'Scheduled';
      } else if (m.status === 'completed') {
        statusLabel = 'Sent';
      }
      
      $list.append(`
        <div class="msg-item">
          <div class="msg-info">
            <div class="msg-contact">${escapeHtml(m.target)}</div>
            <div class="msg-text-preview">${escapeHtml(m.body)}</div>
          </div>
          <div class="msg-meta">
            <div class="msg-time">${timeStr}</div>
            <div class="msg-status status-${m.status}">${statusLabel}</div>
            ${actionBtn}
          </div>
        </div>
      `);
    });
  }

  function checkScheduledTasks() {
    const now = new Date().getTime();
    let changed = false;

    STATE.taskQueue.forEach(t => {
      if (t.status === 'pending') {
        const schedTime = new Date(t.time).getTime();
        if (now >= schedTime) {
          executeTaskFromQueue(t);
          changed = true;
        }
      }
    });

    if (changed) {
      renderScheduledList();
      renderTaskList();
      updateSchedulerStats();
    }
  }

  function executeTaskFromQueue(task) {
    task.status = 'running';
    renderTaskList();

    setTimeout(() => {
      if (task.type === 'whatsapp') {
        task.status = 'ready'; // Stop auto-open, mark as ready
        addChatMessage(`JARVIS: Scheduled message for ${task.target} is ready to send.`, 'assistant');
        logSystemEvent(`Scheduled WhatsApp for ${task.target} is READY.`, 'success');
        JarvisController.speak(`Boss, your scheduled message to ${task.target} is ready to send.`);
        if (!STATE.chatOpen) openChat();
      } else if (task.type === 'email') {
        task.status = 'completed';
        addChatMessage(`[Email Scheduled to ${task.target}]: ${task.body}`, 'user');
        addChatMessage(`JARVIS: Scheduled email for ${task.target} sent successfully.`, 'assistant');
        logSystemEvent(`Scheduled Email for ${task.target} sent.`, 'success');
        JarvisController.speak(`Email sent to ${task.target}, Boss.`);
      } else if (task.type === 'automation') {
        task.status = 'completed';
        runAutomation(task.body);
        logSystemEvent(`Scheduled Routine "${task.target}" started.`, 'process');
        JarvisController.speak(`Starting scheduled routine: ${task.target}, Boss.`);
      }

      renderTaskList();
      renderScheduledList();
      updateSchedulerStats();
    }, 1500);
  }

  function sendNow(taskId) {
    const task = STATE.taskQueue.find(t => String(t.id) === String(taskId));
    if (!task) return;

    const phone = task.extra || task.target;
    const encodedMsg = encodeURIComponent(task.body);
    const waUrl = `https://wa.me/${phone}?text=${encodedMsg}`;

    window.open(waUrl, "_blank");
    task.status = 'completed';
    
    logSystemEvent(`WhatsApp session launched for ${task.target}.`, 'success');
    renderTaskList();
    renderScheduledList();
    updateSchedulerStats();
  }

  function simulateAutoReply(name) {
    const replies = [
      "Thanks! I'll get back to you soon.",
      "Got it. Talk to you later!",
      "Okay, sounds good.",
      "Wait, what? Can you explain further?",
      "👍",
      "I'm a bit busy right now, will call you back."
    ];

    setTimeout(() => {
      const reply = replies[Math.floor(Math.random() * replies.length)];
      addChatMessage(`[WhatsApp from ${name}]: ${reply}`, 'assistant');
      JarvisController.speak(`Incoming message from ${name}, Boss.`);
    }, 4000 + Math.random() * 3000);
  }

  /* ══════════════════════════════════════════════
     Neural Email Automation
     ══════════════════════════════════════════════ */
  function openEmail() {
    STATE.emailOpen = true;
    $('#emailPanel').removeClass('hidden');
    $('#emailTo').val('');
    $('#emailSubject').val('');
    $('#emailMessage').val('');
    $('#emailLogs').html('<div class="log-entry system">Mail server standby... Ready for transmission.</div>');
  }

  function closeEmail() {
    STATE.emailOpen = false;
    $('#emailPanel').addClass('hidden');
  }

  function sendEmail() {
    const to = $('#emailTo').val().trim();
    const sub = $('#emailSubject').val().trim();
    const msg = $('#emailMessage').val().trim();

    if (!to || !sub || !msg) {
      alert('Incomplete data. Recipient, subject, and message are required, Boss.');
      return;
    }

    addEmailLog(`Initializing encrypted transmission to ${to}...`, 'process');
    logSystemEvent(`Email dispatch started for ${to}`, 'process');
    $('#sendEmailBtn').html('<i class="fas fa-spinner fa-spin"></i> TRANSMITTING...').prop('disabled', true);

    // Simulation sequence
    setTimeout(() => {
      addEmailLog('Establishing handshake with mail server...', 'process');
      setTimeout(() => {
        addEmailLog('Uploading data packets to neural network...', 'process');
        setTimeout(() => {
          addEmailLog('Email sent successfully. Connection closed.', 'success');
          logSystemEvent(`Email to ${to} delivered successfully.`, 'success');
          $('#sendEmailBtn').html('<i class="fas fa-paper-plane"></i> DISPATCH MAIL').prop('disabled', false);

          // Feedback in chat
          addChatMessage(`[Neural Mail to ${to}]: ${sub}`, 'user');
          if (!STATE.chatOpen) openChat();
          addChatMessage(`JARVIS: Email transmission complete, Boss. Subject: "${sub}"`, 'assistant');
          JarvisController.speak(`Email sent to ${to}, Boss.`);

          // Clear inputs
          $('#emailTo').val(''); $('#emailSubject').val(''); $('#emailMessage').val('');
        }, 1500);
      }, 1200);
    }, 1000);
  }

  function addEmailLog(msg, type) {
    const $logs = $('#emailLogs');
    $logs.append(`<div class="log-entry ${type}"><i class="fas fa-angle-right"></i> ${msg}</div>`);
    $logs.scrollTop($logs[0].scrollHeight);
  }

  /* ══════════════════════════════════════════════
     Master Task Scheduler
     ══════════════════════════════════════════════ */
  function openScheduler() {
    STATE.schedulerOpen = true;
    $('#schedulerPanel').removeClass('hidden');
    renderTaskList();
    updateSchedulerStats();
  }

  function closeScheduler() {
    STATE.schedulerOpen = false;
    $('#schedulerPanel').addClass('hidden');
  }

  function addTaskToQueue(type, target, body, time, status, extra = '') {
    const task = {
      id: Date.now() + Math.random(),
      type, target, body, time, status, extra
    };
    STATE.taskQueue.unshift(task);
    if (STATE.schedulerOpen) {
      renderTaskList();
      updateSchedulerStats();
    }
  }

  function renderTaskList() {
    const $list = $('#masterTaskList').empty();
    if (STATE.taskQueue.length === 0) {
      $list.append('<div class="msg-empty">No tasks scheduled in the neural queue.</div>');
      return;
    }

    STATE.taskQueue.forEach(t => {
      const icon = t.type === 'whatsapp' ? 'fab fa-whatsapp' : (t.type === 'email' ? 'fas fa-envelope' : 'fas fa-bolt');
      const timeStr = t.time === 'Instant' ? 'Immediate' : new Date(t.time).toLocaleString();

      $list.append(`
        <div class="task-item">
          <div class="task-icon"><i class="${icon}"></i></div>
          <div class="task-details">
            <div class="task-title">${escapeHtml(t.target)}</div>
            <div class="task-sub">${escapeHtml(t.body)}</div>
          </div>
          <div class="task-meta">
            <div class="task-time">${timeStr}</div>
            <div class="task-status-badge status-${t.status}">${t.status}</div>
          </div>
        </div>
      `);
    });
  }

  function updateSchedulerStats() {
    const pending = STATE.taskQueue.filter(t => t.status === 'pending').length;
    const completed = STATE.taskQueue.filter(t => t.status === 'completed' || t.status === 'sent').length;
    $('#pendingCount').text(pending);
    $('#completedCount').text(completed);
  }

  function clearScheduler() {
    STATE.taskQueue = [];
    renderTaskList();
    updateSchedulerStats();
    renderScheduledList();
    logSystemEvent('Task queue cleared by user.', 'process');
  }

  /* ══════════════════════════════════════════════
     System Activity Logging
     ══════════════════════════════════════════════ */
  function logSystemEvent(msg, type = '') {
    const $term = $('#logsTerminal');
    const time = new Date().toLocaleTimeString([], { hour12: false, hour: '2-digit', minute: '2-digit', second: '2-digit' });

    const $line = $(`
      <div class="terminal-line typing ${type}">
        <span class="timestamp">[${time}]</span>
        <span class="msg">${escapeHtml(msg)}</span>
      </div>
    `);

    $term.append($line);

    // Auto-scroll
    $term.scrollTop($term[0].scrollHeight);

    // Remove typing class after animation finishes
    setTimeout(() => {
      $line.removeClass('typing');
    }, 1200);

    // Limit log entries to 50 for performance
    if ($term.children().length > 50) {
      $term.children().first().remove();
    }
  }

  /* ══════════════════════════════════════════════
     Offline Fallback
     ══════════════════════════════════════════════ */
  function offlineFallback(query) {
    const q = query.toLowerCase();
    if (q.includes('time')) return `It's ${new Date().toLocaleTimeString()}.`;
    if (q.includes('date')) return `Today is ${new Date().toLocaleDateString('en-US', { weekday: 'long', year: 'numeric', month: 'long', day: 'numeric' })}.`;
    return 'Backend is offline, Boss. Please run: python server.py';
  }

  /* ══════════════════════════════════════════════
     HUD Clock
     ══════════════════════════════════════════════ */
  function updateHUDClock() {
    const now = new Date();
    $('#hudTime').text(now.toLocaleTimeString('en-US', { hour12: false }));
    $('#hudDate').text(now.toLocaleDateString('en-GB'));
  }

  /* ══════════════════════════════════════════════
     Utilities
     ══════════════════════════════════════════════ */
  function toggleSendBtn(show) {
    if (show) { $('#sendBtn').removeClass('hidden'); $('#micBtn').addClass('hidden'); }
    else { $('#sendBtn').addClass('hidden'); $('#micBtn').removeClass('hidden'); }
  }

  function escapeHtml(s) {
    return String(s)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;')
      .replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  }

  /* ══════════════════════════════════════════════
     Event Bindings
     ══════════════════════════════════════════════ */
  function bindEvents() {

    // ── Mic button: force-reset stale listen state, then enter voice ──
    $('#micBtn').on('click', function () {
      if (!STATE.voiceEnabled) {
        addChatMessage('Voice mode is disabled in settings.', 'assistant');
        openChat(); return;
      }
      if (STATE.voiceModeActive) {
        // Already in voice mode — exit it
        exitVoiceMode(); return;
      }
      // Force-reset isListening in case it got stuck
      STATE.isListening = false;
      enterVoiceMode();
    });

    // ── Stop voice ──
    $('#voiceStopBtn').on('click', exitVoiceMode);

    // ── Continuous listen toggle ──
    $('#continuousBtn').on('click', function () {
      if (!STATE.voiceEnabled) {
        addChatMessage('Voice mode is disabled in settings.', 'assistant');
        openChat(); return;
      }
      toggleContinuousListen();
    });

    // ── Stop Jarvis speaking (button) ──
    $(document).on('click', '#stopJarvisBtn', function () {
      stopJarvis();
    });

    // ── Learn panel ──
    $(document).on('click', '#learnBtn', function () {
      STATE.learnOpen ? closeLearn() : openLearn();
    });
    $(document).on('click', '#learnCloseBtn', closeLearn);
    $(document).on('click', '#learnSubmitBtn', submitLearn);
    $('#learnAnswer').on('keydown', function (e) {
      if (e.ctrlKey && e.key === 'Enter') submitLearn();
    });

    // ── Chat toggle ──
    $('#chatBtn').on('click', () => STATE.chatOpen ? closeChat() : openChat());
    $('#chatCloseBtn').on('click', closeChat);

    // ── Send button ──
    $('#sendBtn').on('click', function () {
      const v = $('#userInput').val().trim();
      if (v) handleUserMessage(v, false);
    });

    // ── Enter key ──
    $('#userInput').on('keydown', function (e) {
      if (e.key === 'Enter') {
        const v = $(this).val().trim();
        if (v) handleUserMessage(v, false);
      }
    });

    // ── Show send while typing ──
    $('#userInput').on('input', function () {
      toggleSendBtn($(this).val().length > 0);
    });

    // ── Settings ──
    $('#settingsBtn, #settingsCtrlBtn').on('click', () =>
      STATE.settingsOpen ? closeSettings() : openSettings());
    $('#settingsCloseBtn').on('click', closeSettings);

    // ── Color theme ──
    $(document).on('click', '.color-pick', function () {
      applyTheme($(this).data('color'));
    });

    // ── Particle toggle ──
    $('#particleToggle').on('change', function () {
      STATE.particleEnabled = this.checked;
      if (window.ParticleGlobe) {
        STATE.particleEnabled ? ParticleGlobe.start() : ParticleGlobe.stop();
      }
    });

    // ── Voice toggle ──
    $('#voiceToggle').on('change', function () { STATE.voiceEnabled = this.checked; });

    // ── Neon slider ──
    $('#neonSlider').on('input', function () {
      const s = parseInt(this.value, 10);
      const t = THEMES[STATE.colorTheme];
      document.documentElement.style.setProperty('--neon-glow',
        `0 0 ${s}px ${t.neon}, 0 0 ${s * 2.5}px ${t.neon}, 0 0 ${s * 5}px ${t.neon}`);
    });

    // ── Header theme cycle ──
    $('#themeBtn').on('click', function () {
      const list = Object.keys(THEMES);
      applyTheme(list[(list.indexOf(STATE.colorTheme) + 1) % list.length]);
    });

    // ── Quick chips ──
    $(document).on('click', '.quick-cmd', function () {
      const cmd = $(this).data('cmd');
      if (cmd) handleUserMessage(cmd, false);
    });

    // ── News Guard panel ──
    $(document).on('click', '#newsGuardBtn', openNewsGuard);
    $(document).on('click', '#newsGuardCloseBtn', closeNewsGuard);
    $(document).on('click', '#verifyNewsBtn', verifyNews);

    // ── Automation panel ──
    $(document).on('click', '#automationBtn', openAutomation);
    $(document).on('click', '#automationCloseBtn', closeAutomation);
    $(document).on('click', '#runAutomationBtn', function () {
      const v = $('#automationInput').val().trim();
      if (v) runAutomation(null, v);
    });
    $(document).on('click', '.routine-chip', function () {
      const r = $(this).data('routine');
      if (r) runAutomation(r);
    });
    $('#automationInput').on('keydown', function (e) {
      if (e.key === 'Enter') {
        const v = $(this).val().trim();
        if (v) runAutomation(null, v);
      }
    });

    // ── Messaging panel ──
    $(document).on('click', '#messagingBtn', openMessaging);
    $(document).on('click', '#messagingCloseBtn', closeMessaging);
    $(document).on('click', '#sendMsgNow', sendInstantMessage);
    $(document).on('click', '#scheduleMsgBtn', scheduleMessage);
    $(document).on('click', '#saveContactBtn', saveContact);
    $(document).on('click', '#deleteContactBtn', deleteContact);

    $('#contactSelect').on('change', function () {
      const val = $(this).val();
      if (val === 'custom') {
        $('#customNumberArea').removeClass('hidden');
        $('#deleteContactBtn').addClass('hidden');
      } else {
        $('#customNumberArea').addClass('hidden');
        if (val && val !== '') $('#deleteContactBtn').removeClass('hidden');
        else $('#deleteContactBtn').addClass('hidden');
      }
    });

    // ── Email panel ──
    $(document).on('click', '#emailBtn', openEmail);
    $(document).on('click', '#emailCloseBtn', closeEmail);
    $(document).on('click', '#sendEmailBtn', sendEmail);

    // ── Scheduler panel ──
    $(document).on('click', '#schedulerBtn', openScheduler);
    $(document).on('click', '#schedulerCloseBtn', closeScheduler);
    $(document).on('click', '#clearSchedulerBtn', clearScheduler);

    // ── Global keyboard shortcuts ──
    $(document).on('keydown', function (e) {
      if (e.ctrlKey && e.key === 'm') { e.preventDefault(); $('#micBtn').trigger('click'); }
      if (e.key === 'Escape') {
        if ($('#voiceMode').is(':visible')) exitVoiceMode();
        if ($('#chatPanel').is(':visible')) closeChat();
        if ($('#settingsPanel').is(':visible')) closeSettings();
      }
      if (e.ctrlKey && e.key === '/') { e.preventDefault(); $('#userInput').focus(); }
    });
  }

  // Public API
  window.JarvisController = {
    openLearn,
    editLearnedItem,
    deleteLearnedItem,
    verifyNews,
    openAutomation,
    openMessaging,
    openEmail,
    openScheduler,
    sendNow,
    speak: (txt) => { $.ajax({ url: API + '/speak', method: 'POST', data: JSON.stringify({ text: txt }) }); }
  };

  $(document).ready(function () {
    initSiriWave();
    bindEvents();
    checkBackend();
    loadContacts();
    setInterval(checkBackend, 10000);
    setInterval(updateHUDClock, 1000);
    setInterval(checkScheduledTasks, 5000);
    updateHUDClock();
  });

})(jQuery);



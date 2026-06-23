/**
 * main.js — Boot Sequence & Orchestration
 * J.A.R.V.I.S AI Interface
 *
 * Sequence:
 *  1. Loader (3.5s) → fill progress bar + status messages
 *  2. Auth screen (face scan animation, 3.5s)
 *  3. Greeting screen (1.8s)
 *  4. Main Interface (permanent)
 */

$(document).ready(function () {
  'use strict';

  /* ══════════════════════════════════════════════
     CRITICAL: Detect file:// and redirect to Flask
     The browser blocks POST requests from file:// due to CORS.
     JARVIS must be accessed via http://localhost:5000
     ══════════════════════════════════════════════ */
  if (location.protocol === 'file:') {
    const SERVER = 'http://localhost:5000';
    // Show a fullscreen blocking overlay with countdown
    $('body').prepend(`
      <div id="redirectOverlay" style="
        position:fixed;inset:0;z-index:99999;
        background:radial-gradient(ellipse at center,#000d1a,#000);
        display:flex;flex-direction:column;align-items:center;justify-content:center;
        gap:24px;font-family:'Orbitron',monospace;text-align:center;padding:20px;">
        <div style="font-size:3rem;">⚠️</div>
        <div style="font-size:1.2rem;color:#ff4466;letter-spacing:4px;text-transform:uppercase;
          text-shadow:0 0 10px #ff4466;">Wrong URL Detected</div>
        <div style="font-size:0.85rem;color:#00d4ff;max-width:500px;line-height:1.8;letter-spacing:1px;">
          You opened JARVIS as a <b style="color:#ff4466">file://</b> URL.<br>
          This blocks voice &amp; command features due to browser security (CORS).<br><br>
          JARVIS must be opened via:<br>
          <code style="background:rgba(0,212,255,0.1);padding:4px 14px;border-radius:6px;
            color:#fff;font-size:1rem;border:1px solid #00d4ff">${SERVER}</code>
        </div>
        <div style="font-size:0.8rem;color:#888;letter-spacing:2px;">
          Redirecting in <span id="redirectCount" style="color:#00d4ff;font-weight:bold">3</span>s...
        </div>
        <button onclick="location.href='${SERVER}'" style="
          padding:10px 32px;border-radius:25px;border:1.5px solid #00d4ff;
          background:rgba(0,212,255,0.1);color:#00d4ff;font-family:inherit;
          font-size:0.85rem;letter-spacing:2px;cursor:pointer;">
          GO NOW →
        </button>
      </div>`);

    let count = 3;
    const countdown = setInterval(function () {
      count--;
      $('#redirectCount').text(count);
      if (count <= 0) {
        clearInterval(countdown);
        location.href = SERVER;
      }
    }, 1000);

    return; // Stop rest of main.js from running
  }


  const statusMessages = [
    'Loading core systems...',
    'Initializing neural network...',
    'Calibrating voice engine...',
    'Connecting to Gemini AI...',
    'Loading particle renderer...',
    'Establishing HUD systems...',
    'Warming up NLP modules...',
    'All systems ready.',
  ];

  let progressVal = 0;
  let msgIdx = 0;

  function advanceLoader() {
    // Speak on first tick
    if (msgIdx === 0) {
      fetch('http://localhost:5000/api/speak', {
        method: 'POST',
        body: JSON.stringify({text: "initializing jarvis"})
      }).catch(()=>{});
    }

    progressVal += Math.random() * 16 + 8;
    if (progressVal > 100) progressVal = 100;
    $('#progressFill').css('width', progressVal + '%');

    if (msgIdx < statusMessages.length) {
      $('#loaderStatus').text(statusMessages[msgIdx]);
      msgIdx++;
    }

    // Blink the init text occasionally
    if (Math.random() < 0.3) {
      $('#loaderText').css('opacity', 0.5);
      setTimeout(() => $('#loaderText').css('opacity', 1), 180);
    }
  }

  // Run loader steps
  const loaderInterval = setInterval(advanceLoader, 380);

  setTimeout(function () {
    clearInterval(loaderInterval);
    $('#progressFill').css('width', '100%');
    $('#loaderStatus').text('All systems ready.');

    // Fade out loader
    setTimeout(function () {
      $('#loaderScreen').css({ opacity: 0, pointerEvents: 'none' });
      setTimeout(() => {
        $('#loaderScreen').addClass('hidden');
        startAuthPhase();
      }, 800);
    }, 500);

  }, 3600);

  /* ══════════════════════════════════════════════
     Auth Phase
     ══════════════════════════════════════════════ */
  const authStatuses = [
    'Scanning facial geometry...',
    'Mapping biometric points...',
    'Verifying retinal pattern...',
    'Cross-referencing identity database...',
    'Access granted.',
  ];

  function startAuthPhase() {
    $('#authScreen').removeClass('hidden');
    
    fetch('http://localhost:5000/api/speak', {
      method: 'POST',
      body: JSON.stringify({text: "biometric identification"})
    }).catch(()=>{});

    let i = 0;
    const authInterval = setInterval(function () {
      if (i < authStatuses.length - 1) {
        $('#authStatus').text(authStatuses[i]);
        i++;
      } else {
        clearInterval(authInterval);
        $('#authStatus').text(authStatuses[authStatuses.length - 1]);
        showAuthSuccess();
      }
    }, 640);
  }

  function showAuthSuccess() {
    fetch('http://localhost:5000/api/speak', {
      method: 'POST',
      body: JSON.stringify({text: "identity verified"})
    }).catch(()=>{});
    setTimeout(function () {
      // Show success overlay
      $('#authSuccess').removeClass('hidden');
      $('#authStatus').text('');

      setTimeout(function () {
        // Fade out auth screen
        $('#authScreen').css({ opacity: 0, pointerEvents: 'none' });
        setTimeout(function () {
          $('#authScreen').addClass('hidden');
          startGreetPhase();
        }, 700);
      }, 1200);
    }, 400);
  }

  /* ══════════════════════════════════════════════
     Greeting Phase
     ══════════════════════════════════════════════ */
  function startGreetPhase() {
    $('#greetScreen').removeClass('hidden');
    typeGreeting();

    setTimeout(function () {
      $('#greetScreen').css({ opacity: 0, pointerEvents: 'none' });
      setTimeout(function () {
        $('#greetScreen').addClass('hidden');
        startMainInterface();
      }, 700);
    }, 2200);
  }

  const greetingPhrases = [
    "Good to see you, Boss.",
    "Welcome back, Boss.",
    "J.A.R.V.I.S Online.",
    "All systems are go.",
  ];

  function typeGreeting() {
    const phrase = greetingPhrases[Math.floor(Math.random() * greetingPhrases.length)];
    const el = document.getElementById('greetTitle');
    el.textContent = '';
    let i = 0;

    const typeInterval = setInterval(function () {
      if (i < phrase.length) {
        el.textContent += phrase[i];
        i++;
      } else {
        clearInterval(typeInterval);
      }
    }, 55);
  }

  /* ══════════════════════════════════════════════
     Main Interface Phase
     ══════════════════════════════════════════════ */
  function startMainInterface() {
    $('#mainInterface').removeClass('hidden');

    // Staggered entrance animations
    $('#hudHeader').css({ opacity: 0, transform: 'translateY(-20px)' });
    $('#aiCoreWrapper').css({ opacity: 0, transform: 'scale(0.5)' });
    $('#askText').css({ opacity: 0, transform: 'translateY(20px)' });
    $('.ask-sub').css({ opacity: 0 });
    $('#inputSection').css({ opacity: 0, transform: 'translateY(30px)' });

    // Animate in sequence
    setTimeout(() => animateIn('#hudHeader', { opacity: 1, transform: 'translateY(0)' }), 100);
    setTimeout(() => animateIn('#aiCoreWrapper', { opacity: 1, transform: 'scale(1)' }), 300);
    setTimeout(() => animateIn('#askText', { opacity: 1, transform: 'translateY(0)' }), 500);
    setTimeout(() => animateIn('.ask-sub', { opacity: 1 }), 650);
    setTimeout(() => animateIn('#inputSection', { opacity: 1, transform: 'translateY(0)' }), 800);

    // Init controller (binds events, starts particle, etc.)
    setTimeout(function () {
      if (window.JarvisController) {
        JarvisController.init();
      }

      // Load voices for speech synthesis
      if ('speechSynthesis' in window) {
        window.speechSynthesis.getVoices();
      }

      // Startup greeting in chat after 1s
      setTimeout(function () {
        const hour = new Date().getHours();
        let tod = 'Good day';
        if (hour < 12) tod = 'Good morning';
        else if (hour < 17) tod = 'Good afternoon';
        else tod = 'Good evening';

        greetUser(tod);
      }, 1000);
    }, 900);
  }

  function greetUser(tod) {
    // Speak startup greeting via Python backend
    const text = "all systems are go, welcome back boss.";
    fetch('http://localhost:5000/api/speak', {
      method: 'POST',
      body: JSON.stringify({text: text})
    }).catch(()=>{});
  }

  function speakStartup(text) {
    // Deprecated for python speech integration
  }

  /* ══════════════════════════════════════════════
     Animation Helper
     ══════════════════════════════════════════════ */
  function animateIn(selector, props) {
    $(selector).css({
      transition: 'all 0.7s cubic-bezier(0.22, 1, 0.36, 1)',
      ...props,
    });
  }

  /* ══════════════════════════════════════════════
     AI Core Hover Effects
     ══════════════════════════════════════════════ */
  $(document).on('mouseenter', '#aiCoreWrapper', function () {
    $(this).css({ transform: 'scale(1.08)', transition: 'transform 0.4s ease' });
  });
  $(document).on('mouseleave', '#aiCoreWrapper', function () {
    $(this).css({ transform: 'scale(1)', transition: 'transform 0.4s ease' });
  });
  $(document).on('click', '#aiCoreWrapper', function () {
    // Click core -> focus input
    $('#userInput').focus();
    // Ripple effect
    createRipple(this);
  });

  function createRipple(el) {
    const $ripple = $('<div class="core-ripple"></div>').css({
      position: 'absolute',
      borderRadius: '50%',
      border: '2px solid var(--neon)',
      width: '160px',
      height: '160px',
      top: '50%', left: '50%',
      transform: 'translate(-50%, -50%) scale(0)',
      opacity: 1,
      pointerEvents: 'none',
      zIndex: 5,
      animation: 'coreRippleAnim 0.8s ease forwards',
    });

    if (!document.getElementById('rippleStyle')) {
      $('<style id="rippleStyle">@keyframes coreRippleAnim { to { transform: translate(-50%,-50%) scale(2.5); opacity: 0; } }</style>').appendTo('head');
    }

    $(el).css('position', 'relative').append($ripple);
    setTimeout(() => $ripple.remove(), 800);
  }

  /* ══════════════════════════════════════════════
     Keyboard Shortcuts
     ══════════════════════════════════════════════ */
  $(document).on('keydown', function (e) {
    // Ctrl+M → toggle mic
    if (e.ctrlKey && e.key === 'm') {
      e.preventDefault();
      $('#micBtn').trigger('click');
    }
    // Escape → close panels
    if (e.key === 'Escape') {
      if ($('#voiceMode').is(':visible')) $('#voiceStopBtn').trigger('click');
      if ($('#chatPanel').is(':visible')) $('#chatCloseBtn').trigger('click');
      if ($('#settingsPanel').is(':visible')) $('#settingsCloseBtn').trigger('click');
    }
    // Ctrl+/ → focus input
    if (e.ctrlKey && e.key === '/') {
      e.preventDefault();
      $('#userInput').focus();
    }
  });

  /* ══════════════════════════════════════════════
     Particle Canvas Resize
     ══════════════════════════════════════════════ */
  let resizeTimeout;
  window.addEventListener('resize', function () {
    clearTimeout(resizeTimeout);
    resizeTimeout = setTimeout(function () {
      const canvas = document.getElementById('particleCanvas');
      if (canvas) {
        canvas.width  = window.innerWidth;
        canvas.height = window.innerHeight;
      }
    }, 200);
  });
});

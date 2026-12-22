/*!
 * AnubisShield VPN — Landing Page JS (Gold Edition)
 * Advanced mouse-reactive particle network + live VPN data (network, status, plans, latency).
 */
(function () {
  'use strict';

  /* =============================================
     RUNTIME CONFIG
     ============================================= */
  const CFG = window.ANUBIS_CONFIG || {};
  const API_BASE = String(CFG.apiBase || '/api').replace(/\/+$/, '');
  const CP_BASE = String(CFG.controlPlaneBase || '/cp').replace(/\/+$/, '');
  const REFRESH_MS = Number(CFG.refreshMs) > 1000 ? Number(CFG.refreshMs) : 30000;

  const $  = (sel, root) => (root || document).querySelector(sel);
  const $$ = (sel, root) => Array.from((root || document).querySelectorAll(sel));

  /** Escape untrusted API text before putting it in innerHTML. */
  function esc(value) {
      return String(value == null ? '' : value)
          .replace(/&/g, '&amp;')
          .replace(/</g, '&lt;')
          .replace(/>/g, '&gt;')
          .replace(/"/g, '&quot;')
          .replace(/'/g, '&#39;');
  }

  async function fetchJSON(url, timeoutMs) {
      const controller = new AbortController();
      const timer = setTimeout(() => controller.abort(), timeoutMs || 7000);
      try {
          const res = await fetch(url, {
              headers: { Accept: 'application/json' },
              cache: 'no-store',
              signal: controller.signal,
          });
          if (!res.ok) throw new Error('HTTP ' + res.status);
          return await res.json();
      } finally {
          clearTimeout(timer);
      }
  }

  /* =============================================
     ADVANCED CANVAS NETWORK BACKGROUND — GOLD EDITION
     Features:
     - Multi-color nodes (gold, teal, green, crimson, amber)
     - Hub/regular node hierarchy
     - Mouse force field (repulsion + glow boost)
     - Cursor connection lines to nearest nodes
     - Click shockwave rings
     - Energy pulse particles along edges
     - Interactive grid that brightens near cursor
     - Organic flocking motion
     ============================================= */
  const canvas = document.getElementById('net-canvas');
  if (canvas) {
      const ctx = canvas.getContext('2d');
      const isMobile = !window.matchMedia('(pointer: fine)').matches;

      // ── Color Palette (Gold Theme) ──────────────────────────────────
      const COLORS = {
          gold:      [245, 200, 66],    // primary gold #f5c842
          goldLight: [255, 220, 100],   // light gold
          teal:      [45, 212, 191],    // teal #2dd4bf
          green:     [0, 229, 160],     // green #00e5a0 (secondary)
          crimson:   [255, 107, 107],   // crimson #ff6b6b
          amber:     [245, 166, 35],    // amber #f5a623
      };

      // ── Configuration ──────────────────────────────────
      const NODE_COUNT = isMobile ? 38 : 68;
      const HUB_COUNT   = isMobile ? 5 : 9;
      const CONNECT_DIST = 170;
      const MOUSE_RADIUS = 200;
      const MOUSE_FORCE  = 0.3;
      const MAX_PULSES   = 6;
      const MAX_SHOCKWAVES = 3;

      const nodes = [];
      const energyPulses = [];
      const shockwaves = [];
      const mouse = { x: -999, y: -999, active: false };
      let frameCount = 0;

      // ── Resize ─────────────────────────────────────────
      function resize() {
          canvas.width = window.innerWidth;
          canvas.height = window.innerHeight;
      }
      resize();
      window.addEventListener('resize', resize);

      // ── Build Nodes ────────────────────────────────────
      function randomColor() {
          const r = Math.random();
          if (r < 0.45) return COLORS.gold;
          if (r < 0.65) return COLORS.teal;
          if (r < 0.80) return COLORS.green;
          if (r < 0.92) return COLORS.crimson;
          return COLORS.amber;
      }

      for (let i = 0; i < NODE_COUNT; i++) {
          const isHub = i < HUB_COUNT;
          const color = isHub
              ? ([COLORS.goldLight, COLORS.teal, COLORS.crimson, COLORS.amber][Math.floor(Math.random() * 4)])
              : randomColor();
          const baseR = isHub ? (Math.random() * 1.8 + 2.2) : (Math.random() * 1.3 + 0.7);
          nodes.push({
              x: Math.random() * canvas.width,
              y: Math.random() * canvas.height,
              vx: (Math.random() - 0.5) * (isHub ? 0.15 : 0.35),
              vy: (Math.random() - 0.5) * (isHub ? 0.15 : 0.35),
              baseR,
              r: baseR,
              glowR: baseR * 4,
              pulse: Math.random() * Math.PI * 2,
              pulseSpeed: isHub ? 0.01 : 0.022,
              isHub,
              color,
              targetVx: 0,
              targetVy: 0,
          });
      }

      // ── Mouse Events ───────────────────────────────────
      if (!isMobile) {
          document.addEventListener('mousemove', (e) => {
              mouse.x = e.clientX;
              mouse.y = e.clientY;
              mouse.active = true;
          });
          document.addEventListener('mouseleave', () => {
              mouse.active = false;
          });
          document.addEventListener('click', (e) => {
              if (shockwaves.length < MAX_SHOCKWAVES) {
                  shockwaves.push({
                      x: e.clientX,
                      y: e.clientY,
                      radius: 0,
                      maxRadius: 160,
                      opacity: 0.6,
                  });
              }
          });
      }

      // ── Spawn Energy Pulse ─────────────────────────────
      function spawnPulse() {
          if (energyPulses.length >= MAX_PULSES) return;
          const shuffled = [...nodes].sort(() => Math.random() - 0.5);
          for (let i = 0; i < shuffled.length; i++) {
              for (let j = i + 1; j < shuffled.length; j++) {
                  const dx = shuffled[i].x - shuffled[j].x;
                  const dy = shuffled[i].y - shuffled[j].y;
                  const dist = Math.sqrt(dx * dx + dy * dy);
                  if (dist < CONNECT_DIST * 0.8) {
                      energyPulses.push({
                          from: shuffled[i],
                          to: shuffled[j],
                          progress: 0,
                          speed: 0.003 + Math.random() * 0.006,
                          color: shuffled[i].color,
                      });
                      return;
                  }
              }
          }
      }
      setInterval(() => {
          if (document.hidden) return;
          if (Math.random() < 0.5) spawnPulse();
      }, 2500);

      // ── Draw Helpers ───────────────────────────────────
      function rgba(color, alpha) {
          return `rgba(${color[0]},${color[1]},${color[2]},${alpha})`;
      }

      function drawNode(n) {
          const glowAlpha = 0.08 + Math.sin(n.pulse) * 0.04;
          const glowGrad = ctx.createRadialGradient(n.x, n.y, n.r * 0.5, n.x, n.y, n.glowR);
          glowGrad.addColorStop(0, rgba(n.color, glowAlpha * 3));
          glowGrad.addColorStop(1, rgba(n.color, 0));
          ctx.beginPath();
          ctx.arc(n.x, n.y, n.glowR, 0, Math.PI * 2);
          ctx.fillStyle = glowGrad;
          ctx.fill();

          const coreAlpha = 0.45 + Math.sin(n.pulse) * 0.2;
          const coreGrad = ctx.createRadialGradient(n.x, n.y, 0, n.x, n.y, n.r);
          coreGrad.addColorStop(0, rgba(n.color, coreAlpha + 0.3));
          coreGrad.addColorStop(0.4, rgba(n.color, coreAlpha));
          coreGrad.addColorStop(1, rgba(n.color, 0));
          ctx.beginPath();
          ctx.arc(n.x, n.y, n.r, 0, Math.PI * 2);
          ctx.fillStyle = coreGrad;
          ctx.fill();
      }

      function drawEdge(x1, y1, x2, y2, color, alpha, width) {
          const grad = ctx.createLinearGradient(x1, y1, x2, y2);
          grad.addColorStop(0, rgba(color, alpha));
          grad.addColorStop(0.5, rgba(color, alpha * 0.3));
          grad.addColorStop(1, rgba(color, alpha));
          ctx.beginPath();
          ctx.strokeStyle = grad;
          ctx.lineWidth = width || 0.7;
          ctx.moveTo(x1, y1);
          ctx.lineTo(x2, y2);
          ctx.stroke();
      }

      // ── Draw Interactive Grid ───────────────────────────
      const GRID_CELL = 60;
      function drawGrid() {
          const baseAlpha = 0.018;
          const breathOffset = Math.sin(frameCount * 0.003) * 0.007;
          const mouseRadius = 300;
          const mx = mouse.x, my = mouse.y, mActive = mouse.active;

          for (let x = 0; x <= canvas.width; x += GRID_CELL) {
              const lineDist = mActive ? Math.abs(x - mx) : Infinity;
              const boost = lineDist < mouseRadius ? (1 - lineDist / mouseRadius) * 0.09 : 0;
              const alpha = Math.min(0.14, baseAlpha + breathOffset + boost);
              ctx.strokeStyle = rgba(COLORS.gold, alpha);
              ctx.lineWidth = 0.5;
              ctx.beginPath();
              ctx.moveTo(x, 0);
              ctx.lineTo(x, canvas.height);
              ctx.stroke();
          }

          for (let y = 0; y <= canvas.height; y += GRID_CELL) {
              const lineDist = mActive ? Math.abs(y - my) : Infinity;
              const boost = lineDist < mouseRadius ? (1 - lineDist / mouseRadius) * 0.09 : 0;
              const alpha = Math.min(0.14, baseAlpha + breathOffset + boost);
              ctx.strokeStyle = rgba(COLORS.gold, alpha);
              ctx.lineWidth = 0.5;
              ctx.beginPath();
              ctx.moveTo(0, y);
              ctx.lineTo(canvas.width, y);
              ctx.stroke();
          }

          if (mActive) {
              const startX = Math.max(0, Math.floor((mx - mouseRadius) / GRID_CELL) * GRID_CELL);
              const startY = Math.max(0, Math.floor((my - mouseRadius) / GRID_CELL) * GRID_CELL);
              const endX = Math.min(canvas.width, mx + mouseRadius);
              const endY = Math.min(canvas.height, my + mouseRadius);

              for (let x = startX; x <= endX; x += GRID_CELL) {
                  for (let y = startY; y <= endY; y += GRID_CELL) {
                      const cx = x + GRID_CELL / 2;
                      const cy = y + GRID_CELL / 2;
                      const dist = Math.hypot(cx - mx, cy - my);
                      if (dist < mouseRadius) {
                          const fillAlpha = (1 - dist / mouseRadius) * 0.035;
                          ctx.fillStyle = rgba(COLORS.gold, fillAlpha);
                          ctx.fillRect(x, y, GRID_CELL, GRID_CELL);
                      }
                  }
              }
          }
      }

      // ── Main Draw Loop ─────────────────────────────────
      function drawNetwork() {
          ctx.clearRect(0, 0, canvas.width, canvas.height);
          frameCount++;

          const mx = mouse.x, my = mouse.y, mActive = mouse.active;

          drawGrid();

          // Update nodes
          for (const n of nodes) {
              if (mActive) {
                  const dx = n.x - mx;
                  const dy = n.y - my;
                  const dist = Math.sqrt(dx * dx + dy * dy);
                  if (dist < MOUSE_RADIUS && dist > 1) {
                      const force = (1 - dist / MOUSE_RADIUS) * MOUSE_FORCE;
                      n.targetVx += (dx / dist) * force;
                      n.targetVy += (dy / dist) * force;
                      n.glowR = n.baseR * (4 + (1 - dist / MOUSE_RADIUS) * 8);
                      n.r = n.baseR * (1 + (1 - dist / MOUSE_RADIUS) * 0.6);
                  } else {
                      n.glowR += (n.baseR * 4 - n.glowR) * 0.08;
                      n.r += (n.baseR - n.r) * 0.08;
                  }
              }

              n.vx += (n.targetVx - n.vx) * 0.04;
              n.vy += (n.targetVy - n.vy) * 0.04;
              n.targetVx *= 0.96;
              n.targetVy *= 0.96;

              if (frameCount % 30 === 0) {
                  n.targetVx += (Math.random() - 0.5) * 0.1;
                  n.targetVy += (Math.random() - 0.5) * 0.1;
              }

              n.x += n.vx;
              n.y += n.vy;
              n.pulse += n.pulseSpeed;

              if (n.x < -20) n.targetVx += 0.3;
              if (n.x > canvas.width + 20) n.targetVx -= 0.3;
              if (n.y < -20) n.targetVy += 0.3;
              if (n.y > canvas.height + 20) n.targetVy -= 0.3;
          }

          for (let i = energyPulses.length - 1; i >= 0; i--) {
              const p = energyPulses[i];
              p.progress += p.speed;
              if (p.progress >= 1) energyPulses.splice(i, 1);
          }

          for (let i = shockwaves.length - 1; i >= 0; i--) {
              const sw = shockwaves[i];
              sw.radius += 2.5;
              sw.opacity -= 0.012;
              if (sw.opacity <= 0 || sw.radius > sw.maxRadius) shockwaves.splice(i, 1);
          }

          // Draw edges
          for (let i = 0; i < nodes.length; i++) {
              for (let j = i + 1; j < nodes.length; j++) {
                  const dx = nodes[i].x - nodes[j].x;
                  const dy = nodes[i].y - nodes[j].y;
                  const dist = Math.sqrt(dx * dx + dy * dy);
                  if (dist < CONNECT_DIST) {
                      let alpha = (1 - dist / CONNECT_DIST) * 0.22;
                      let width = 0.6;
                      const color = nodes[i].isHub || nodes[j].isHub ? COLORS.gold : nodes[i].color;

                      if (mActive) {
                          const midX = (nodes[i].x + nodes[j].x) / 2;
                          const midY = (nodes[i].y + nodes[j].y) / 2;
                          const midDist = Math.hypot(midX - mx, midY - my);
                          if (midDist < MOUSE_RADIUS * 0.8) {
                              const boost = 1 - midDist / (MOUSE_RADIUS * 0.8);
                              alpha += boost * 0.3;
                              width += boost * 1.2;
                          }
                      }

                      drawEdge(nodes[i].x, nodes[i].y, nodes[j].x, nodes[j].y, color, alpha, width);
                  }
              }
          }

          // Cursor connections
          if (mActive) {
              const nearest = nodes
                  .map((n) => ({ node: n, dist: Math.hypot(n.x - mx, n.y - my) }))
                  .sort((a, b) => a.dist - b.dist)
                  .slice(0, 4);

              for (const { node, dist } of nearest) {
                  if (dist < MOUSE_RADIUS * 1.3) {
                      const alpha = 0.35 * (1 - dist / (MOUSE_RADIUS * 1.3));
                      const pulseAlpha = alpha * (0.7 + Math.sin(frameCount * 0.08) * 0.3);
                      ctx.setLineDash([4, 6]);
                      drawEdge(mx, my, node.x, node.y, COLORS.gold, pulseAlpha, 1.0);
                      ctx.setLineDash([]);
                  }
              }

              const haloGrad = ctx.createRadialGradient(mx, my, 0, mx, my, MOUSE_RADIUS * 0.6);
              haloGrad.addColorStop(0, rgba(COLORS.gold, 0.06));
              haloGrad.addColorStop(1, rgba(COLORS.gold, 0));
              ctx.beginPath();
              ctx.arc(mx, my, MOUSE_RADIUS * 0.6, 0, Math.PI * 2);
              ctx.fillStyle = haloGrad;
              ctx.fill();
          }

          for (const n of nodes) drawNode(n);

          for (const p of energyPulses) {
              const px = p.from.x + (p.to.x - p.from.x) * p.progress;
              const py = p.from.y + (p.to.y - p.from.y) * p.progress;
              const pulseR = 2.5;
              const pulseGrad = ctx.createRadialGradient(px, py, 0, px, py, pulseR);
              pulseGrad.addColorStop(0, rgba(p.color, 0.9));
              pulseGrad.addColorStop(0.5, rgba(p.color, 0.4));
              pulseGrad.addColorStop(1, rgba(p.color, 0));
              ctx.beginPath();
              ctx.arc(px, py, pulseR, 0, Math.PI * 2);
              ctx.fillStyle = pulseGrad;
              ctx.fill();
          }

          for (const sw of shockwaves) {
              ctx.beginPath();
              ctx.arc(sw.x, sw.y, sw.radius, 0, Math.PI * 2);
              ctx.strokeStyle = rgba(COLORS.gold, sw.opacity);
              ctx.lineWidth = 1.5;
              ctx.stroke();

              if (sw.radius > 12) {
                  ctx.beginPath();
                  ctx.arc(sw.x, sw.y, sw.radius - 8, 0, Math.PI * 2);
                  ctx.strokeStyle = rgba(COLORS.gold, sw.opacity * 0.5);
                  ctx.lineWidth = 0.8;
                  ctx.stroke();
              }
          }

          requestAnimationFrame(drawNetwork);
      }

      drawNetwork();
  }

  /* =============================================
     CURSOR GLOW
     ============================================= */
  const glow = document.getElementById('cursor-glow');
  if (glow && window.matchMedia('(pointer: fine)').matches) {
      let mX = -400, mY = -400;
      let cX = -400, cY = -400;

      document.addEventListener('mousemove', (e) => {
          mX = e.clientX;
          mY = e.clientY;
      });

      (function animateCursor() {
          cX += (mX - cX) * 0.1;
          cY += (mY - cY) * 0.1;
          glow.style.left = cX + 'px';
          glow.style.top  = cY + 'px';
          requestAnimationFrame(animateCursor);
      })();
  } else if (glow) {
      glow.style.display = 'none';
  }

  /* =============================================
     SCROLL PROGRESS BAR
     ============================================= */
  const progressBar = document.getElementById('scroll-progress');
  if (progressBar) {
      const updateProgress = () => {
          const docHeight = document.documentElement.scrollHeight - window.innerHeight;
          const pct = docHeight > 0 ? (window.scrollY / docHeight) * 100 : 0;
          progressBar.style.width = pct + '%';
      };
      window.addEventListener('scroll', updateProgress, { passive: true });
      updateProgress();
  }

  /* =============================================
     NAV — scrolled class
     ============================================= */
  const navWrapper = document.getElementById('nav-wrapper');
  if (navWrapper) {
      const updateNav = () => navWrapper.classList.toggle('scrolled', window.scrollY > 40);
      updateNav();
      window.addEventListener('scroll', updateNav, { passive: true });
  }

  /* =============================================
     MOBILE NAV
     ============================================= */
  const hamburger = document.getElementById('hamburger');
  const mobileNav = document.getElementById('mobile-nav');

  if (hamburger && mobileNav) {
      const toggleMenu = (open) => {
          hamburger.classList.toggle('open', open);
          mobileNav.classList.toggle('open', open);
          mobileNav.setAttribute('aria-hidden', String(!open));
          hamburger.setAttribute('aria-expanded', String(open));
          document.body.style.overflow = open ? 'hidden' : '';
      };

      hamburger.addEventListener('click', () => {
          toggleMenu(!hamburger.classList.contains('open'));
      });

      $$('a', mobileNav).forEach((link) => {
          link.addEventListener('click', () => toggleMenu(false));
      });

      document.addEventListener('keydown', (e) => {
          if (e.key === 'Escape') toggleMenu(false);
      });
  }

  /* =============================================
     TYPEWRITER EFFECT (hero accent)
     ============================================= */
  const typeTarget = document.getElementById('typewriter-target');
  if (typeTarget) {
      const phrases = ['Shielded.', 'Private.', 'Encrypted.', 'Protected.'];
      let phraseIdx = 0;
      let charIdx = 0;
      let deleting = false;
      let paused = false;

      const cursor = document.createElement('span');
      cursor.className = 'tw-cursor';
      typeTarget.after(cursor);

      function type() {
          const current = phrases[phraseIdx];
          if (paused) return;

          if (deleting) {
              charIdx--;
              typeTarget.textContent = current.slice(0, charIdx);
              if (charIdx === 0) {
                  deleting = false;
                  phraseIdx = (phraseIdx + 1) % phrases.length;
                  setTimeout(type, 400);
                  return;
              }
              setTimeout(type, 55);
          } else {
              charIdx++;
              typeTarget.textContent = current.slice(0, charIdx);
              if (charIdx === current.length) {
                  paused = true;
                  setTimeout(() => {
                      paused = false;
                      deleting = true;
                      type();
                  }, 2200);
                  return;
              }
              setTimeout(type, 90);
          }
      }

      setTimeout(type, 1200);
  }

  /* =============================================
     SCROLL REVEAL (IntersectionObserver)
     ============================================= */
  const revealEls = $$('.reveal');
  if (revealEls.length && 'IntersectionObserver' in window) {
      const observer = new IntersectionObserver(
          (entries) => {
              entries.forEach((entry) => {
                  if (entry.isIntersecting) {
                      entry.target.classList.add('visible');
                      observer.unobserve(entry.target);
                  }
              });
          },
          { threshold: 0.12, rootMargin: '0px 0px -40px 0px' }
      );
      revealEls.forEach((el) => observer.observe(el));
  } else {
      revealEls.forEach((el) => el.classList.add('visible'));
  }

  /* =============================================
     ANIMATED COUNTERS (for any .stat-num[data-target])
     ============================================= */
  function easeOutQuart(t) {
      return 1 - Math.pow(1 - t, 4);
  }

  function animateCounter(el) {
      const target = parseFloat(el.dataset.target);
      const decimal = parseInt(el.dataset.decimal || '0', 10);
      const suffix = el.dataset.suffix || '';
      const prefix = el.dataset.prefix || '';
      const duration = 1600;
      const start = performance.now();

      function update(now) {
          const progress = Math.min((now - start) / duration, 1);
          const value = easeOutQuart(progress) * target;
          el.textContent = prefix + value.toFixed(decimal) + suffix;
          if (progress < 1) requestAnimationFrame(update);
      }

      requestAnimationFrame(update);
  }

  const statNums = $$('.stat-num[data-target]');
  if (statNums.length && 'IntersectionObserver' in window) {
      const statsObserver = new IntersectionObserver(
          (entries) => {
              entries.forEach((entry) => {
                  if (entry.isIntersecting) {
                      animateCounter(entry.target);
                      statsObserver.unobserve(entry.target);
                  }
              });
          },
          { threshold: 0.5 }
      );
      statNums.forEach((el) => statsObserver.observe(el));
  }

  /* =============================================
     FAQ ACCORDION
     ============================================= */
  $$('.faq-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
          const item = btn.closest('.faq-item');
          const isOpen = item.classList.contains('open');

          $$('.faq-item.open').forEach((openItem) => {
              openItem.classList.remove('open');
              const openBtn = $('.faq-btn', openItem);
              if (openBtn) openBtn.setAttribute('aria-expanded', 'false');
          });

          if (!isOpen) {
              item.classList.add('open');
              btn.setAttribute('aria-expanded', 'true');
          }
      });
  });

  /* =============================================
     ANALYTICS — CTA click tracking
     ============================================= */
  $$('[data-analytics]').forEach((el) => {
      el.addEventListener('click', () => {
          window.dataLayer = window.dataLayer || [];
          window.dataLayer.push({
              event: 'launch_cta_click',
              cta: el.getAttribute('data-analytics'),
              label: el.textContent.trim(),
          });
      });
  });

  /* =============================================
     ACTIVE NAV LINK HIGHLIGHT (scroll-spy)
     ============================================= */
  const spySections = ['features', 'network', 'pricing', 'privacy', 'faq', 'support']
      .map((id) => document.getElementById(id))
      .filter(Boolean);
  const navLinks = $$('.nav-link');

  if (spySections.length && navLinks.length && 'IntersectionObserver' in window) {
      const spy = new IntersectionObserver(
          (entries) => {
              entries.forEach((entry) => {
                  if (!entry.isIntersecting) return;
                  navLinks.forEach((link) => {
                      const href = link.getAttribute('href');
                      link.classList.toggle('nav-link--active', href === '#' + entry.target.id);
                  });
              });
          },
          { threshold: 0.25, rootMargin: '-70px 0px -55% 0px' }
      );
      spySections.forEach((s) => spy.observe(s));
  }

  /* =============================================
     LIVE DATA — network, status, plans, latency
     ============================================= */
  const REGION_INFO = {
      au: { name: 'Australia', flag: '🇦🇺' },
      br: { name: 'Brazil', flag: '🇧🇷' },
      ca: { name: 'Canada', flag: '🇨🇦' },
      de: { name: 'Germany', flag: '🇩🇪' },
      es: { name: 'Spain', flag: '🇪🇸' },
      fi: { name: 'Finland', flag: '🇫🇮' },
      fr: { name: 'France', flag: '🇫🇷' },
      gb: { name: 'United Kingdom', flag: '🇬🇧' },
      in: { name: 'India', flag: '🇮🇳' },
      it: { name: 'Italy', flag: '🇮🇹' },
      jp: { name: 'Japan', flag: '🇯🇵' },
      nl: { name: 'Netherlands', flag: '🇳🇱' },
      se: { name: 'Sweden', flag: '🇸🇪' },
      sg: { name: 'Singapore', flag: '🇸🇬' },
      us: { name: 'United States', flag: '🇺🇸' },
  };

  function regionInfo(code) {
      const key = String(code || '').toLowerCase();
      if (REGION_INFO[key]) return REGION_INFO[key];
      const letters = key.slice(0, 2).toUpperCase();
      const flag = letters.length === 2
          ? String.fromCodePoint(...[...letters].map((c) => 127397 + c.charCodeAt(0)))
          : '🌐';
      return { name: letters || 'Unknown', flag };
  }

  const live = {
      nodes: [],
      regions: [],
      activeRegion: 'all',
      plans: [],
      status: null,
      ping: null,
      lastUpdated: null,
  };

  function nodeStatusClass(status) {
      const s = String(status || '').toLowerCase();
      if (s === 'healthy' || s === 'online' || s === 'operational') return 'ok';
      if (s === 'degraded' || s === 'warning') return 'warn';
      return 'bad';
  }

  function fmtTime(date) {
      try {
          return date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' });
      } catch (_) {
          return '—';
      }
  }

  function setText(sel, text) {
      const el = $(sel);
      if (el) el.textContent = text;
  }

  /* ── Network ───────────────────────────────────────── */
  function renderRegionTabs() {
      const host = $('#region-tabs');
      if (!host) return;

      const counts = new Map();
      live.nodes.forEach((n) => {
          const code = String(n.region || '').toLowerCase();
          counts.set(code, (counts.get(code) || 0) + 1);
      });

      const codes = [...counts.keys()].sort();
      const tabs = [{
          code: 'all',
          label: 'All regions',
          flag: '🌍',
          count: live.nodes.length,
      }].concat(codes.map((code) => {
          const info = regionInfo(code);
          return { code, label: info.name, flag: info.flag, count: counts.get(code) };
      }));

      host.innerHTML = tabs.map((tab) => `
          <button class="region-tab${live.activeRegion === tab.code ? ' active' : ''}" type="button"
              role="tab" data-region="${esc(tab.code)}"
              aria-selected="${live.activeRegion === tab.code ? 'true' : 'false'}">
              <span class="region-tab-flag">${tab.flag}</span>
              <span>${esc(tab.label)}</span>
              <span class="region-tab-count">${tab.count}</span>
          </button>
      `).join('');

      $$('.region-tab', host).forEach((btn) => {
          btn.addEventListener('click', () => {
              live.activeRegion = btn.dataset.region || 'all';
              renderRegionTabs();
              renderNodes();
          });
      });
  }

  function renderNodes() {
      const host = $('#nodes-grid');
      if (!host) return;

      const list = live.nodes.filter((n) =>
          live.activeRegion === 'all' ||
          String(n.region || '').toLowerCase() === live.activeRegion
      );

      if (!list.length) {
          host.innerHTML = '<div class="empty-state">No nodes reported for this region.</div>';
          return;
      }

      host.innerHTML = list.map((n) => {
          const code = String(n.region || '').toLowerCase();
          const info = regionInfo(code);
          const status = String(n.status || 'unknown').toLowerCase();
          const cls = nodeStatusClass(status);
          const max = Number(n.max_sessions) || 0;
          const activeSessions = Number(n.active_sessions) || 0;
          const pct = max > 0 ? Math.min(100, Math.round((activeSessions / max) * 100)) : 0;
          const port = String(n.endpoint || '').split(':').pop() || '51820';
          return `
              <article class="node-card" data-region="${esc(code)}">
                  <div class="node-card-top">
                      <span class="node-flag" aria-hidden="true">${info.flag}</span>
                      <div class="node-title">
                          <div class="node-region">${esc(info.name)}</div>
                          <div class="node-name">${esc(n.name || 'wireguard-node')}</div>
                      </div>
                      <span class="node-badge ${cls}">${esc(status)}</span>
                  </div>
                  <div class="node-load-row">
                      <span>Active tunnels</span>
                      <span class="node-load-val">${activeSessions} / ${max || '∞'}</span>
                  </div>
                  <div class="node-bar" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${pct}">
                      <span style="width:${pct}%"></span>
                  </div>
                  <div class="node-foot">
                      <span class="mono-tag">WireGuard · UDP ${esc(port)}</span>
                      <span class="node-live">${activeSessions > 0 ? activeSessions + ' live' : 'idle'}</span>
                  </div>
              </article>
          `;
      }).join('');
  }

  function renderNetworkSummary() {
      const all = live.nodes;
      const regions = new Set(all.map((n) => String(n.region || '').toLowerCase()).filter(Boolean));
      const healthy = all.filter((n) => nodeStatusClass(n.status) === 'ok');
      const activeSessions = all.reduce((sum, n) => sum + (Number(n.active_sessions) || 0), 0);
      const capacity = all.reduce((sum, n) => sum + (Number(n.max_sessions) || 0), 0);

      setText('#stat-regions', String(regions.size));
      setText('#stat-nodes', all.length ? `${healthy.length}/${all.length}` : '—');
      setText('#stat-sessions', String(activeSessions));

      const dot = $('#network-status-dot');
      const text = $('#network-status-text');
      if (dot && text) {
          const bad = all.filter((n) => nodeStatusClass(n.status) === 'bad').length;
          const degraded = all.filter((n) => nodeStatusClass(n.status) === 'warn').length;
          if (bad > 0) {
              dot.className = 'live-dot bad';
              text.textContent = `${bad} node${bad > 1 ? 's' : ''} offline · ${healthy.length} healthy`;
          } else if (degraded > 0) {
              dot.className = 'live-dot warn';
              text.textContent = `${degraded} node${degraded > 1 ? 's' : ''} degraded · ${healthy.length} healthy`;
          } else {
              dot.className = 'live-dot';
              text.textContent = `All ${all.length} nodes healthy across ${regions.size} regions · ${activeSessions} active tunnels`;
          }
      }
      setText('#status-updated', fmtTime(live.lastUpdated || new Date()));
      void capacity;
  }

  async function loadNetwork(options) {
      const silent = options && options.silent;
      try {
          const data = await fetchJSON(`${CP_BASE}/v1/nodes`);
          if (!data || !Array.isArray(data.nodes)) throw new Error('Unexpected node payload');
          live.nodes = data.nodes;
          live.lastUpdated = new Date();
          renderRegionTabs();
          renderNodes();
          renderNetworkSummary();
      } catch (error) {
          const host = $('#nodes-grid');
          if (host) {
              host.innerHTML = `
                  <div class="empty-state error-state">
                      <strong>Live network feed is unavailable.</strong>
                      <span>Start the control plane on port 8010 and refresh, or retry in a moment.</span>
                      <button class="btn btn-outline btn-sm" type="button" onclick="location.reload()">Retry</button>
                  </div>`;
          }
          const dot = $('#network-status-dot');
          const text = $('#network-status-text');
          if (dot) dot.className = 'live-dot bad';
          if (text) text.textContent = 'Control plane unreachable — showing cached layout';
          setText('#stat-regions', '—');
          setText('#stat-nodes', '—');
          setText('#stat-sessions', '—');
          if (!silent) console.warn('[landing] loadNetwork failed:', error);
      }
  }

  /* ── Service status ────────────────────────────────── */
  const STATUS_LABEL = {
      operational: 'All Systems Operational',
      degraded: 'Partially Degraded Service',
      major_outage: 'Major Service Outage',
      outage: 'Service Outage',
  };

  function componentStatusClass(status) {
      const s = String(status || '').toLowerCase();
      if (s === 'operational') return 'ok';
      if (s === 'outage') return 'bad';
      return 'warn';
  }

  function renderStatusComponents(components) {
      const host = $('#status-components');
      if (!host) return;
      if (!components.length) {
          host.innerHTML = '';
          return;
      }
      host.innerHTML = components.map((c) => `
          <div class="status-comp">
              <span class="status-comp-dot ${componentStatusClass(c.status)}"></span>
              <div class="status-comp-body">
                  <div class="status-comp-name">${esc(c.name)}</div>
                  <div class="status-comp-desc">${esc(c.description || c.status)}</div>
              </div>
              <span class="status-comp-val">${esc(c.status)}</span>
          </div>
      `).join('');
  }

  async function loadStatus(options) {
      const silent = options && options.silent;
      try {
          const data = await fetchJSON(`${API_BASE}/v1/status`);
          if (!data) throw new Error('Empty status payload');
          live.status = data;

          const overall = String(data.overall_status || 'operational').toLowerCase();
          const label = STATUS_LABEL[overall] || 'Service Status Unknown';

          renderStatusComponents(Array.isArray(data.components) ? data.components : []);

          const ctaHead = $('#cta-status-head');
          if (ctaHead) ctaHead.textContent = label;
          const ind = $('#cta-status-indicator');
          if (ind) {
              ind.className = 'sp-indicator ' + (overall === 'operational' ? '' : overall === 'degraded' ? 'warn' : 'bad');
          }
          const apiComp = (data.components || []).find((c) => /api/i.test(c.name || ''));
          setText('#cta-api-status', apiComp ? apiComp.status : '—');

          const networkText = $('#network-status-text');
          if (networkText && live.nodes.length === 0) networkText.textContent = label;
      } catch (error) {
          const ctaHead = $('#cta-status-head');
          if (ctaHead) ctaHead.textContent = 'Status feed unavailable';
          const ind = $('#cta-status-indicator');
          if (ind) ind.className = 'sp-indicator bad';
          setText('#cta-api-status', 'unreachable');
          renderStatusComponents([]);
          if (!silent) console.warn('[landing] loadStatus failed:', error);
      }
  }

  /* ── Plans / pricing ───────────────────────────────── */
  const FALLBACK_PLANS = [
      { code: 'free', display_name: 'Free', monthly_price_cents: 0, max_devices: 1 },
      { code: 'pro', display_name: 'Pro', monthly_price_cents: 999, max_devices: 5 },
      { code: 'family', display_name: 'Family', monthly_price_cents: 1999, max_devices: 10 },
  ];

  function planPerks(plan) {
      const code = String(plan.code || '').toLowerCase();
      const devices = Number(plan.max_devices) || 1;
      const perks = [
          `Up to ${devices} device${devices === 1 ? '' : 's'}`,
          'WireGuard 256-bit encryption',
          'All live regions & smart rebind',
          'Zero-logs architecture',
          'DNS leak protection',
      ];
      if (code === 'pro') {
          perks.splice(3, 0, 'Priority beta support');
      }
      if (code === 'family') {
          perks.splice(3, 0, 'Family device management', 'Priority beta support');
      }
      return perks;
  }

  function renderPlans(plans, fallback) {
      const host = $('#plans-grid');
      const note = $('#plans-note');
      if (!host) return;

      host.innerHTML = plans.map((plan) => {
          const code = String(plan.code || '').toLowerCase();
          const featured = code === 'pro';
          const priceCents = Number(plan.monthly_price_cents) || 0;
          const amount = priceCents === 0 ? 'Free' : '$' + (priceCents / 100).toFixed(2);
          const period = priceCents === 0 ? 'forever' : '/ month';
          const ctaLabel = priceCents === 0 ? 'Start free' : 'Choose ' + (plan.display_name || code);
          const perks = planPerks(plan).map((p) => `<li>${esc(p)}</li>`).join('');
          return `
              <article class="plan-card${featured ? ' featured' : ''} reveal visible">
                  ${featured ? '<div class="plan-ribbon">Most popular</div>' : ''}
                  <div class="plan-top">
                      <span class="plan-code">${esc(code || 'plan')}</span>
                      <span class="plan-devices">${Number(plan.max_devices) || 1} device${Number(plan.max_devices) === 1 ? '' : 's'}</span>
                  </div>
                  <h3 class="plan-name">${esc(plan.display_name || code)}</h3>
                  <div class="plan-price">
                      <span class="plan-amount">${esc(amount)}</span>
                      <span class="plan-period">${esc(period)}</span>
                  </div>
                  <ul class="plan-perks">${perks}</ul>
                  <a class="btn ${featured ? 'btn-accent' : 'btn-outline'} plan-cta" href="#download" data-analytics="plan-${esc(code)}">${esc(ctaLabel)}</a>
              </article>
          `;
      }).join('');

      if (note) {
          note.textContent = fallback
              ? 'Live pricing is temporarily unavailable — showing standard plans.'
              : `Live from the billing API · updated ${fmtTime(new Date())}`;
          note.classList.toggle('warn', !!fallback);
      }
  }

  async function loadPlans(options) {
      const silent = options && options.silent;
      try {
          const data = await fetchJSON(`${API_BASE}/v1/billing/plans`);
          const plans = Array.isArray(data) ? data : [];
          if (!plans.length) throw new Error('No plans returned');
          plans.sort((a, b) => (Number(a.monthly_price_cents) || 0) - (Number(b.monthly_price_cents) || 0));
          live.plans = plans;
          renderPlans(plans, false);
      } catch (error) {
          live.plans = FALLBACK_PLANS;
          renderPlans(FALLBACK_PLANS, true);
          if (!silent) console.warn('[landing] loadPlans failed:', error);
      }
  }

  /* ── API latency / connection check ────────────────── */
  function pingQuality(ms) {
      if (ms < 50) return 'Excellent — local edge response';
      if (ms < 150) return 'Good — responsive API path';
      if (ms < 400) return 'Fair — noticeable latency';
      return 'High latency — check your connection';
  }

  async function measurePing(options) {
      const silent = options && options.silent;
      const started = performance.now();
      try {
          await fetch(`${API_BASE}/health/live`, { cache: 'no-store', headers: { Accept: 'application/json' } });
          const ms = Math.max(1, Math.round(performance.now() - started));
          live.ping = ms;

          setText('#stat-latency', `${ms} ms`);
          setText('#ping-value', String(ms));
          setText('#cta-latency', String(ms));
          const detail = $('#ping-detail');
          if (detail) {
              detail.textContent = `${pingQuality(ms)} · measured ${fmtTime(new Date())}`;
              detail.className = 'ping-detail ' + (ms < 150 ? 'ok' : ms < 400 ? 'warn' : 'bad');
          }
          return ms;
      } catch (error) {
          setText('#stat-latency', '—');
          setText('#ping-value', '—');
          setText('#cta-latency', '—');
          const detail = $('#ping-detail');
          if (detail) {
              detail.textContent = 'API unreachable — check that port 8000 is running';
              detail.className = 'ping-detail bad';
          }
          if (!silent) console.warn('[landing] measurePing failed:', error);
          return null;
      }
  }

  /* ── Refresh orchestration ─────────────────────────── */
  async function refreshAll(options) {
      await Promise.allSettled([
          loadNetwork(options),
          loadStatus(options),
          measurePing(options),
          loadPlans(options),
      ]);
  }

  const refreshBtn = $('#refresh-network');
  if (refreshBtn) {
      refreshBtn.addEventListener('click', async () => {
          refreshBtn.classList.add('is-loading');
          refreshBtn.disabled = true;
          await refreshAll();
          refreshBtn.classList.remove('is-loading');
          refreshBtn.disabled = false;
      });
  }

  const pingBtn = $('#ping-btn');
  if (pingBtn) {
      pingBtn.addEventListener('click', async () => {
          pingBtn.classList.add('is-loading');
          pingBtn.disabled = true;
          setText('#ping-value', '…');
          await measurePing();
          pingBtn.classList.remove('is-loading');
          pingBtn.disabled = false;
      });
  }

  // Initial load + periodic refresh (paused while the tab is hidden)
  refreshAll();
  setInterval(() => {
      if (!document.hidden) refreshAll({ silent: true });
  }, REFRESH_MS);

  document.addEventListener('visibilitychange', () => {
      if (!document.hidden) refreshAll({ silent: true });
  });

}());

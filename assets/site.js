// MK Times: the phone menu, the share button and analytics.
{
  const mast = document.querySelector('.mast');
  const burger = document.querySelector('.burger');
  const menu = open => {
    mast.classList.toggle('open', open);
    burger.setAttribute('aria-expanded', open);
    burger.setAttribute('aria-label', open ? 'Close menu' : 'Menu');
  };
  burger.addEventListener('click', () => menu(!mast.classList.contains('open')));
  document.addEventListener('keydown', e => { if (e.key === 'Escape' && mast.classList.contains('open')) { menu(false); burger.focus(); } });
  document.addEventListener('click', e => { if (!mast.contains(e.target)) menu(false); });

  // Phones open their own share sheet; elsewhere the link is copied
  document.querySelectorAll('[data-share]').forEach(b => b.addEventListener('click', async () => {
    const link = location.href.split(/[?#]/)[0];
    const words = b.querySelector('span');
    try {
      if (navigator.share && matchMedia('(pointer: coarse)').matches) await navigator.share({ title: document.querySelector('h1').textContent, url: link });
      else { await navigator.clipboard.writeText(link); words.textContent = 'Link copied'; }
    } catch (err) { if (err.name !== 'AbortError') words.textContent = 'Couldn’t share'; }
  }));
}

// Google Analytics counts visits, without a cookie question. The switch under Privacy on the About page turns it off, and
// on again, in this browser. Automated browsers, such as our own checks, and browsers that send a Global Privacy Control
// signal aren't counted. Opening any page with ?analytics=off stops this browser's visits from being counted.
{
  const tag = document.currentScript.dataset.analytics;
  const live = location.origin === new URL(document.querySelector('link[rel=canonical]').href).origin;
  const button = document.querySelector('[data-switch]');
  let choice = null, loaded = false;
  const save = v => { choice = v; try { localStorage.setItem('analytics', v); } catch (err) { /* private browsing */ } };
  try { choice = localStorage.getItem('analytics'); } catch (err) { /* private browsing */ }
  if (/[?&]analytics=off(&|$)/.test(location.search)) save('off');
  const robot = navigator.webdriver || /HeadlessChrome|Claude-Agent/.test(navigator.userAgent);
  let on = choice ? choice === 'on' : !robot && !navigator.globalPrivacyControl;

  const start = () => {
    if (loaded || !tag || !live) return;
    loaded = true;
    window.dataLayer = window.dataLayer || [];
    window.gtag = function () { window.dataLayer.push(arguments); };
    window.gtag('consent', 'default', { analytics_storage: 'granted', ad_storage: 'denied', ad_user_data: 'denied', ad_personalization: 'denied' });
    window.gtag('js', new Date());
    const s = document.createElement('script');
    s.async = true;
    s.src = 'https://www.googletagmanager.com/gtm.js?id=' + tag;
    document.head.append(s);
  };
  if (on) start();

  if (button) {
    const paint = () => { button.textContent = on ? 'Turn off analytics' : 'Turn on analytics'; button.hidden = false; };
    button.addEventListener('click', () => {
      on = !on;
      save(on ? 'on' : 'off');
      if (on) start();
      else if (loaded) {
        window.gtag('consent', 'update', { analytics_storage: 'denied' });
        for (const c of document.cookie.split('; ')) {
          const name = c.split('=')[0];
          if (name.startsWith('_ga')) for (const d of ['', '; domain=.' + location.hostname]) document.cookie = `${name}=; max-age=0; path=/${d}`;
        }
        location.reload();  // the only way to unload Google's script
      }
      paint();
    });
    paint();
  }
}

// navbar.custom.js
// Enhancements for the custom navbar:
// - set active class by pathname
// - close any open Bootstrap dropdowns when clicking outside (fallback)
// - simple keyboard accessibility for dropdowns

(function(){
  // Mark active nav-link based on pathname
  try {
    const links = document.querySelectorAll('.custom-navbar .nav-link');
    const path = window.location.pathname.replace(/\/+$/, '') || '/';
    links.forEach(a=>{
      const href = a.getAttribute('href');
      if(!href || href === '#') return;
      // normalize
      const norm = href.replace(/\/+$/, '') || '/';
      if(path === norm || path.startsWith(norm)){
        a.classList.add('active');
      }
    });
  } catch(e){ console.warn('navbar.custom: active link script error', e); }

  // Close Bootstrap dropdowns on outside click (works with native bootstrap dropdowns too)
  document.addEventListener('click', function(e){
    const opened = document.querySelectorAll('.dropdown.show');
    if(opened.length === 0) return;
    let clickInsideDropdown = false;
    opened.forEach(dd=>{
      if(dd.contains(e.target)) clickInsideDropdown = true;
    });
    if(!clickInsideDropdown){
      // Use Bootstrap's dropdown hide if available
      try {
        opened.forEach(dd=>{
          const toggle = dd.querySelector('[data-toggle="dropdown"], [data-bs-toggle="dropdown"]');
          if(toggle){
            // If bootstrap's Dropdown API is available
            if(typeof bootstrap !== 'undefined' && bootstrap.Dropdown){
              const inst = bootstrap.Dropdown.getInstance(toggle);
              if(inst) inst.hide();
            } else {
              // fallback: remove show class
              dd.classList.remove('show');
              const menu = dd.querySelector('.dropdown-menu');
              if(menu) menu.classList.remove('show');
              if(toggle) toggle.setAttribute('aria-expanded', 'false');
            }
          }
        });
      } catch(err){ /* silent */ }
    }
  });

  // Keyboard accessibility for dropdown toggles: toggle on Enter/Space
  document.addEventListener('keydown', function(e){
    if(e.key === 'Enter' || e.key === ' '){
      const active = document.activeElement;
      if(active && (active.matches('[data-toggle="dropdown"], [data-bs-toggle="dropdown"], .dropdown-toggle'))){
        e.preventDefault();
        active.click();
      }
    }
  });

  // Optional: nicer behavior for search input "Esc" to clear and blur
  try {
    const search = document.getElementById('nav-search');
    if(search){
      search.addEventListener('keydown', function(e){
        if(e.key === 'Escape'){
          this.value = '';
          this.blur();
        }
      });
    }
  } catch(e){ /* ignore */ }
})();
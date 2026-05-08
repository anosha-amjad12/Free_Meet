// Smooth scroll for anchor links
document.querySelectorAll('a[href^="#"]').forEach((link) => {
  link.addEventListener('click', (e) => {
    const target = document.querySelector(link.getAttribute('href'));
    if (target) {
      e.preventDefault();
      target.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }
  });
});

// Navbar background on scroll
const nav = document.querySelector('.nav');
window.addEventListener('scroll', () => {
  if (window.scrollY > 20) {
    nav.style.boxShadow = '0 1px 3px rgba(0,0,0,0.1)';
  } else {
    nav.style.boxShadow = 'none';
  }
});

// Animate elements on scroll
const observerOptions = { threshold: 0.1, rootMargin: '0px 0px -50px 0px' };
const observer = new IntersectionObserver((entries) => {
  entries.forEach((entry) => {
    if (entry.isIntersecting) {
      entry.target.style.opacity = '1';
      entry.target.style.transform = 'translateY(0)';
    }
  });
}, observerOptions);

document.querySelectorAll('.feature-card, .step, .pricing-card').forEach((el) => {
  el.style.opacity = '0';
  el.style.transform = 'translateY(20px)';
  el.style.transition = 'opacity 0.6s ease, transform 0.6s ease';
  observer.observe(el);
});

// Typing animation in demo card
const typingSegment = document.querySelector('.typing p');
if (typingSegment) {
  const fullText = typingSegment.textContent.replace('|', '');
  let i = 0;
  typingSegment.textContent = '';

  function typeChar() {
    if (i < fullText.length) {
      typingSegment.textContent = fullText.slice(0, i + 1) + '|';
      i++;
      setTimeout(typeChar, 80);
    } else {
      // Blinking cursor after typing completes
      setInterval(() => {
        const text = typingSegment.textContent;
        typingSegment.textContent = text.endsWith('|')
          ? text.slice(0, -1)
          : text + '|';
      }, 500);
    }
  }

  // Start typing when hero is visible
  const heroObserver = new IntersectionObserver((entries) => {
    if (entries[0].isIntersecting) {
      setTimeout(typeChar, 1000);
      heroObserver.disconnect();
    }
  });
  heroObserver.observe(document.querySelector('.hero'));
}

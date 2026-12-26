(() => {
  const form = document.getElementById('form');
  const username = document.getElementById('username');
  const password = document.getElementById('password');
  const errorBox = document.getElementById('error');
  const submit = document.getElementById('submit');
  const tabLogin = document.getElementById('tab-login');
  const tabRegister = document.getElementById('tab-register');
  const hint = document.getElementById('hint');
  let mode = 'login';

  function setMode(next) {
    mode = next;
    const isLogin = next === 'login';
    tabLogin.setAttribute('aria-selected', String(isLogin));
    tabRegister.setAttribute('aria-selected', String(!isLogin));
    password.autocomplete = isLogin ? 'current-password' : 'new-password';
    submit.textContent = isLogin ? 'Log in' : 'Create account';
    hint.textContent = isLogin
      ? 'Use the JARVIS password to enter the main account, or create a new account with your own password.'
      : 'Each account gets its own chats, memory and settings. Your password is stored only as a safe hash.';
    errorBox.textContent = '';
  }

  tabLogin.addEventListener('click', () => setMode('login'));
  tabRegister.addEventListener('click', () => setMode('register'));

  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    errorBox.textContent = '';

    const name = username.value.trim();
    const secret = password.value;

    if (name.length < 2) {
      errorBox.textContent = 'Enter a username with at least 2 characters.';
      username.focus();
      return;
    }
    if (secret.length < 6) {
      errorBox.textContent = 'Password must be at least 6 characters.';
      password.focus();
      return;
    }

    submit.disabled = true;

    try {
      const response = await fetch(mode === 'login' ? '/auth/login' : '/auth/register', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ username: name, password: secret }),
      });
      const data = await response.json().catch(() => ({}));
      if (response.ok && data.success) {
        window.location.replace('/');
        return;
      }
      errorBox.textContent = data.error || 'Could not log in. Try again.';
    } catch (error) {
      errorBox.textContent = 'Cannot reach the server. Check your connection and try again.';
    } finally {
      submit.disabled = false;
    }
  });

  // Already logged in? Go straight to the app.
  fetch('/auth/me').then((response) => {
    if (response.ok) window.location.replace('/');
  }).catch(() => {});
})();

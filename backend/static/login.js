(() => {
  const form = document.getElementById('form');
  const username = document.getElementById('username');
  const password = document.getElementById('password');
  const labelPassword = document.getElementById('label-password');
  const recovery = document.getElementById('recovery');
  const labelRecovery = document.getElementById('label-recovery');
  const errorBox = document.getElementById('error');
  const submit = document.getElementById('submit');
  const hint = document.getElementById('hint');
  const goOn = document.getElementById('continue');
  const tabs = {
    login: document.getElementById('tab-login'),
    register: document.getElementById('tab-register'),
    reset: document.getElementById('tab-reset'),
  };
  let mode = 'login';

  const HINTS = {
    login: 'Use the JARVIS password to enter the main account, or create a new account with your own password.',
    register: 'Each account gets its own chats, memory and settings. Your password is stored only as a safe hash.',
    reset: 'Enter the recovery code you saved at signup, then pick a new password.',
  };

  function setMode(next) {
    mode = next;
    Object.entries(tabs).forEach(([key, tab]) => {
      tab.setAttribute('aria-selected', String(key === next));
    });
    const isReset = next === 'reset';
    recovery.hidden = !isReset;
    labelRecovery.hidden = !isReset;
    labelPassword.textContent = isReset ? 'New password' : 'Password';
    password.placeholder = isReset ? 'New password (6+ characters)' : 'At least 6 characters';
    password.autocomplete = next === 'login' ? 'current-password' : 'new-password';
    submit.textContent = next === 'login' ? 'Log in' : next === 'register' ? 'Create account' : 'Reset password';
    hint.textContent = HINTS[next];
    goOn.hidden = true;
    errorBox.textContent = '';
  }

  Object.entries(tabs).forEach(([key, tab]) => {
    tab.addEventListener('click', () => setMode(key));
  });

  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    errorBox.textContent = '';
    goOn.hidden = true;

    const name = username.value.trim();
    const secret = password.value;
    const code = recovery.value.trim();

    if (name.length < 2) {
      errorBox.textContent = 'Enter a username with at least 2 characters.';
      username.focus();
      return;
    }
    if (mode === 'reset' && code.length < 4) {
      errorBox.textContent = 'Enter the recovery code you saved at signup.';
      recovery.focus();
      return;
    }
    if (secret.length < 6) {
      errorBox.textContent = mode === 'reset' ? 'New password must be at least 6 characters.' : 'Password must be at least 6 characters.';
      password.focus();
      return;
    }

    submit.disabled = true;

    try {
      const path = mode === 'login' ? '/auth/login' : mode === 'register' ? '/auth/register' : '/auth/reset';
      const payload = mode === 'reset' ? { username: name, recovery: code, new_password: secret } : { username: name, password: secret };
      const response = await fetch(path, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      const data = await response.json().catch(() => ({}));
      if (response.ok && data.success) {
        if (mode === 'login') {
          window.location.replace('/');
          return;
        }
        if (mode === 'register') {
          recovery.value = '';
          password.value = '';
          hint.textContent = `Account created. Save your recovery code: ${data.recovery || ''} — it resets your password if you forget it. You are logged in.`;
          goOn.hidden = false;
          return;
        }
        recovery.value = '';
        password.value = '';
        const newCode = data.recovery || '';
        setMode('login');
        hint.textContent = `Password reset. Your new recovery code is ${newCode}. Save it, then log in with your new password.`;
        return;
      }
      errorBox.textContent = data.error || 'Could not continue. Try again.';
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

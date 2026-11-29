document.getElementById('login').addEventListener('submit', async e => {
  e.preventDefault();
  const button = e.target.querySelector('button');
  const error = document.getElementById('error');
  button.disabled = true; error.textContent = '';
  try {
    const r = await fetch('/api/v1/auth/login', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({username:document.getElementById('username').value.trim(),password:document.getElementById('password').value})});
    if (!r.ok) { error.textContent = r.status === 401 ? 'Usuario o contraseña incorrectos.' : 'No se pudo iniciar sesión.'; return; }
    location.replace('/');
  } catch (_) { error.textContent = 'No se pudo conectar con el servidor.'; }
  finally { button.disabled = false; }
});
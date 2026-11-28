import React, { useEffect, useState } from 'react';
import { createRoot } from 'react-dom/client';
import './styles.css';

function App() {
  const [apiState, setApiState] = useState('Checking API…');
  useEffect(() => {
    fetch('/api/health')
      .then((r) => { if (!r.ok) throw new Error(`HTTP ${r.status}`); return r.json(); })
      .then((data) => setApiState(`${data.service}: ${data.status}`))
      .catch(() => setApiState('API unavailable'));
  }, []);

  return (
    <main className="page">
      <p className="eyebrow">EECE 503M · Software Security</p>
      <h1>Multi-Vendor Marketplace</h1>
      <p className="subtitle">Project scaffold initialized. Functional features have not yet been implemented.</p>
      <section className="panel">
        <h2>Infrastructure smoke check</h2>
        <p>{apiState}</p>
        <small>This is only a connectivity check, not evidence of application security.</small>
      </section>
    </main>
  );
}

createRoot(document.getElementById('root')).render(<App />);

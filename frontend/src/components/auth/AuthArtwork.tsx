import type { CSSProperties } from 'react';

export function AuthArtwork() {
  return (
    <div className="auth-backdrop" aria-hidden="true"
      style={{ '--auth-artwork': "url('/images/auth/novabank-titanium.webp')" } as CSSProperties}>
      <span className="auth-ribbon auth-ribbon-lower" />
      <span className="auth-ribbon auth-ribbon-upper" />
    </div>
  );
}

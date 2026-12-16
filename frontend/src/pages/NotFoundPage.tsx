import { Link } from 'react-router-dom'

export default function NotFoundPage() {
  return (
    <main className="auth">
      <div className="auth__aurora" aria-hidden="true" />
      <div className="auth__vignette" aria-hidden="true" />
      <section className="auth-card" aria-labelledby="notfound-title">
        <p className="eyebrow">404</p>
        <h1 className="auth-card__title" id="notfound-title">
          Nothing here
        </h1>
        <p className="auth-card__sub">That page does not exist — or it moved.</p>
        <Link to="/studio" className="btn-primary">
          Go to the studio
        </Link>
      </section>
    </main>
  )
}

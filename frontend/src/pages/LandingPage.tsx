import IntroSplash from '../components/landing/IntroSplash'
import {
  Capabilities,
  FinalCta,
  FlowShowcase,
  Hero,
  HowItWorks,
  LandingFooter,
  LandingHeader,
} from '../components/landing/LandingSections'

export default function LandingPage() {
  return (
    <div className="landing">
      <IntroSplash />
      <div className="auth__aurora" aria-hidden="true" />
      <div className="auth__vignette" aria-hidden="true" />
      <LandingHeader />
      <main className="landing__main">
        <Hero />
        <HowItWorks />
        <FlowShowcase />
        <Capabilities />
        <FinalCta />
      </main>
      <LandingFooter />
    </div>
  )
}

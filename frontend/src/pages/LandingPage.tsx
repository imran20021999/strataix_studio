import IntroSplash from '../components/landing/IntroSplash'
import {
  Faq,
  Features,
  FinalCta,
  HowItWorks,
  LandingFooter,
  QuickStart,
  Workspaces,
} from '../components/landing/LandingBlocks'
import { Hero, LandingHeader, ScrollProgress } from '../components/landing/LandingSections'
import { useHashScroll } from '../lib/useHashScroll'

export default function LandingPage() {
  useHashScroll()
  return (
    <div className="landing">
      <IntroSplash />
      <ScrollProgress />
      <div className="auth__aurora" aria-hidden="true" />
      <div className="auth__vignette" aria-hidden="true" />
      <LandingHeader />
      <main className="landing__main">
        <Hero />
        <HowItWorks />
        <Features />
        <Workspaces />
        <QuickStart />
        <Faq />
        <FinalCta />
      </main>
      <LandingFooter />
    </div>
  )
}

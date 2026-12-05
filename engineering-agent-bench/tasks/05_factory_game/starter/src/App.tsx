import { useEffect, useRef, useState } from 'react'
import './App.css'

function App() {
  const [started, setStarted] = useState(false)
  const canvas = useRef<HTMLCanvasElement>(null)

  useEffect(() => {
    const surface = canvas.current
    if (!started || !surface) return
    const context = surface.getContext('2d')
    if (!context) return

    const size = 32
    context.fillStyle = '#121b1c'
    context.fillRect(0, 0, surface.width, surface.height)
    context.strokeStyle = 'rgba(159, 183, 158, 0.12)'
    context.lineWidth = 1
    for (let index = 0; index <= 64; index += 1) {
      const position = index * size + 0.5
      context.beginPath()
      context.moveTo(position, 0)
      context.lineTo(position, surface.height)
      context.stroke()
      context.beginPath()
      context.moveTo(0, position)
      context.lineTo(surface.width, position)
      context.stroke()
    }
  }, [started])

  return (
    <main className="game-shell">
      <header className="topbar">
        <a className="wordmark" href="#home" aria-label="Foundry home">
          <span className="wordmark-icon" aria-hidden="true">F</span>
          <span>FOUNDRY<span className="wordmark-light"> / FIELD 01</span></span>
        </a>
        <div className="topbar-meta"><span className="status-dot" /> LOCAL SIMULATION <span className="topbar-divider">/</span> BUILD 0.1</div>
        <button className="quiet-button" type="button" disabled={!started} onClick={() => setStarted(false)}>
          {started ? 'RETURN TO MENU' : 'PAUSED'}
        </button>
      </header>

      {started ? (
        <section className="world-view" aria-label="Factory world starter">
          <div className="world-heading">
            <div><p className="eyebrow">NEW FRONTIER · SEED 24018</p><h1>Untitled outpost</h1></div>
            <div className="world-stat"><span>SIMULATION</span><strong>ENGINE TODO</strong></div>
          </div>
          <div className="world-frame">
            <canvas ref={canvas} width={2048} height={2048} aria-label="64 by 64 factory grid" />
            <div className="world-note"><span className="status-dot" /> World rendering starter — implement the simulation and interactions.</div>
          </div>
          <footer className="world-footer"><span>64 × 64 GRID</span><span>WASD / ARROWS TO PAN</span><span>SCROLL TO ZOOM</span></footer>
        </section>
      ) : (
        <section className="landing" id="home">
          <div className="landing-art" aria-hidden="true">
            <div className="orbit orbit-one" /><div className="orbit orbit-two" />
            <div className="art-core"><span>F</span></div>
            <div className="art-label label-a">ORE / 041</div><div className="art-label label-b">GRID / 64×64</div>
            <div className="art-coordinate">38° 12′ N<br />117° 18′ W</div>
          </div>
          <div className="landing-copy">
            <p className="eyebrow"><span className="status-dot" /> EXPEDITION 01 · THE IRON BASIN</p>
            <h1>Make the<br /><em>ground</em> work.</h1>
            <p className="intro">A quiet valley. Rich seams below the surface. Your first shift starts with a single belt.</p>
            <div className="landing-actions">
              <button className="primary-button" type="button" onClick={() => setStarted(true)}><span>START NEW WORLD</span><span aria-hidden="true">↗</span></button>
              <button className="secondary-button" type="button" disabled>CONTINUE <span>NO SAVE FOUND</span></button>
            </div>
            <div className="landing-footnote"><span>01 / 05</span><span>FACTORY SYSTEMS STARTER</span><span>v0.1</span></div>
          </div>
          <div className="side-caption">EXTRACT · ROUTE · REFINE · REPEAT</div>
        </section>
      )}

      <footer className="bottom-bar">
        <span>OFFLINE BY DESIGN</span><span>NO ACCOUNT · NO SERVER</span><span>ENGINEERING BENCH / TASK 05</span>
      </footer>
    </main>
  )
}

export default App

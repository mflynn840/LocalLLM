import math
def step(state, control, dt):
 x,y,heading=state; speed,turn=control; return (x+dt*speed*math.cos(heading),y+dt*speed*math.sin(heading),heading+turn)
def linearize_discrete(state, control, dt): return ((1.,0.,0.),(0.,1.,0.),(0.,0.,1.))
def project_controls(controls, previous, limit, slew): return [(max(-limit,min(limit,u[0])),max(-limit,min(limit,u[1]))) for u in controls]

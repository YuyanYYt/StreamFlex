// The same lab.html EXP-01 renderer powers the full laboratory and the
// assistant. Each launcher and chat panel gets its own simulation state.
import { experimentDefaults, mountExperiment } from '../lab/experimentRenderers'

const id = 'exp-01'
export const vortexDefaults = () => experimentDefaults(id)

export function mountAssistantVortex(canvas, props) {
  return mountExperiment(canvas, id, () => {
    const [speed, density, twist] = props.params
    return [props.busy ? Math.min(1, speed + .35) : speed, density, twist]
  }, () => props.compact)
}

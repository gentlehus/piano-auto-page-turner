import { useAlignmentStore } from '../store/alignmentStore'

export const useAlignment = () => {
  const store = useAlignmentStore()

  // Add alignment at current playback time
  const addAlignmentAtCurrent = (staffId: string) => {
    const time = store.playback.currentTime
    return store.addAlignment({
      staffId,
      midiTime: time,
      confidence: 1.0,
    })
  }

  // Get interpolated time for a staff
  const getStaffTime = (staffId: string) => {
    const direct = store.alignments.find(a => a.staffId === staffId)
    if (direct) return direct.midiTime
    return store.getInterpolatedTime(staffId)
  }

  // Get all interpolated times
  const getAllTimes = () => store.getAllInterpolatedTimes()

  return {
    ...store,
    addAlignmentAtCurrent,
    getStaffTime,
    getAllTimes,
  }
}
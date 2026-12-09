import { AppLayout } from "@/components/layout/AppLayout"
import { CamerasPage } from "@/components/camera/CamerasPage"
import { useCameras } from "@/hooks/useCameras"

export default function App() {
  const state = useCameras()
  return (
    <AppLayout cameras={state.cameras} view={state.view} onView={state.changeView}>
      <CamerasPage state={state} />
    </AppLayout>
  )
}

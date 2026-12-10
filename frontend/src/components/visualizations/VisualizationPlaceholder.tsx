import { FontAwesomeIcon, type FontAwesomeIconProps } from '@fortawesome/react-fontawesome'

type VisualizationPlaceholderProps = {
  icon: FontAwesomeIconProps['icon']
  message: string
}

export function VisualizationPlaceholder({ icon, message }: VisualizationPlaceholderProps) {
  return (
    <div className="visualization-placeholder">
      <FontAwesomeIcon icon={icon} size="2x" aria-hidden="true" />
      <p>{message}</p>
    </div>
  )
}

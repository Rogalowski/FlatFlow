/** Chart.js draws on a canvas, which does not inherit the font of the page. Every view with a chart
 *  imports this file for its effect. */
import { Chart } from 'chart.js'

Chart.defaults.font.family = getComputedStyle(document.body).fontFamily

\pointAndClickOn

\include "gui.ly"

% Neutralizza \pageBreak per le parti individuali
pageBreak = #(define-music-function () () (make-music 'SequentialMusic 'void #t))

\paper {
    
    paper-width = 21.01\cm
    paper-height = 29.69\cm
    top-margin = 1.0\cm
    bottom-margin = 2.0\cm
    left-margin = 1.0\cm
    right-margin = 1.0\cm
    indent = 1.6161538461538463\cm
    short-indent = 0.935668016194332\cm
    }

dita = {
  \override StringNumber.add-stem-support = ##t
  \override StrokeFinger.avoid-slur = #'outside
  \override StrokeFinger.add-stem-support = ##t
  \override StrokeFinger.font-size = #0
  \override StrokeFinger.text = #calc-custom-stroke-text
  \override StringNumber.staff-padding = #'1.5
  \override Staff.OttavaBracket.dash-period = #0.2
  \override StringNumber.bound-details.down.padding = #2
  \override Accidental.extra-offset = #'(0.25 . 0)
  \override Fingering.extra-offset = #'(0.25 . 0)
  \override Glissando.extra-offset = #'(-0.25 . 0)
  \override Glissando.bound-details.right.padding = #1.5
  \override Glissando.minimum-length = #5
  \override Glissando.springs-and-rods = #ly:spanner::set-spacing-rods
  \override Glissando.thickness = #2
  \override Score.Arpeggio.X-offset = #'-1.5
}

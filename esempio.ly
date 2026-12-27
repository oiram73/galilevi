\version "2.24.0"
\language "english"
\include "gui.ly"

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

\paper {
  #(set-paper-size "a4")
  indent = 28\mm
}

global = {
  \key c \major
  \time 4/4
  \tempo 4 = 100
}

chitarraClassicaaOne = \relative c' {
  \global
  \dita
  % Chitarra classica - voce 1 - qui seguono le note
   a4 b c d
   e f g a a,
   b c d e
   f g a a, b
   c d e f
   g a a, b c
   d e f g a
}

chitarraClassicaaTwo = \relative c' {
  \global
  \dita
  % Chitarra classica - voce 2 - qui seguono le note
   
}

\score {
  <<
    \new Staff \with {
      instrumentName = "Chitarra classica"
      midiInstrument = "acoustic guitar (nylon)"
    } {
      \clef "treble_8"
      << \chitarraClassicaaOne \\ \chitarraClassicaaTwo >>
    }
  >>
  \layout { }
  \header {
    title = "Nuovo Brano"
    meter = "Chitarra"
    tagline = ##f
  }
}

% Il blocco midi con unfoldRepeats serve per far
% suonare i repeat volta nel file MIDI generato.
\score {
  \new Voice {
    \unfoldRepeats \new StaffGroup
      <<
        \new Staff \with {
          instrumentName = "Chitarra classica"
          midiInstrument = "acoustic guitar (nylon)"
        } {
          \clef "treble_8"
          << \chitarraClassicaaOne \\ \chitarraClassicaaTwo >>
        }
      >>
  }
  \midi {
    \tempo 4 = 100
  }
}

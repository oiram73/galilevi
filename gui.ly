\version "2.24.0"

%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%
%                             IMPOSTAZIONI FOGLIO                        %
%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%
\paper {
  print-page-number = ##t
  between-system-spacing = #'((basic-distance . 12) (minimum-distance . 8) (padding . 1))
  ragged-bottom = ##f
  ragged-last = ##f
  ragged-last-bottom = ##f
  left-margin = 1\cm
  inner-margin = 0\cm
  right-margin = 1\cm
  top-margin = 1\cm      % Aggiunto per mantenere il layout verticale compatto
  bottom-margin = 1\cm   % Scommentato per mantenere il layout verticale compatto
  print-all-headers = ##t
}

%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%
%                             COLORI E GRAFICA                           %
%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%
cred = {
  \override Stem.color = #red
  \override NoteHead.color = #red
}
cgreen = {
  \override Stem.color = #green
  \override NoteHead.color = #green
}
cblack = {
  \override Stem.color = #black
  \override NoteHead.color = #black
  \override Beam.color = #black
}
cblue = {
  \override Stem.color = #blue
  \override NoteHead.color = #blue
}

%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%
%                           TESTI, MARKUP E SEGNI                        %
%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%
app = ^\markup { "app." }
qt = \markup \italic { "quasi tasto" }
tbp = \markup \italic { "tra buca e ponte" }
po = \markup \italic { "ponte" }
no = \markup \italic { "norm." }
ta = \markup \italic { "tasto" }
pa = \markup \italic { "2° ponte" }
pe = \markup \italic { "3° ponte" }
na = \markup \italic { "2° norm." }
ne = \markup \italic { "3° norm." }
to = \markup \italic { "tasto" }
te = \markup \italic { "3° tasto" }

I   = \markup { "I" }
II  = \markup { "II" }
III = \markup { "III" }
IV  = \markup { "IV" }
V   = \markup { "V" }
VI  = \markup { "VI" }
VII = \markup \tiny {"VII"}

tu = ^\tenuto
td = _\tenuto
ar = \arpeggio

crpoco = #(make-music 'CrescendoEvent 'span-direction START 'span-type 'text 'span-text "cresc. poco a poco")
ralpoco = #(make-music 'CrescendoEvent 'span-direction START 'span-type 'text 'span-text "poco rall.")
rando = #(make-music 'CrescendoEvent 'span-direction START 'span-type 'text 'span-text "ral -- len tan do")

#(define-markup-list-command (paragraph layout props args) (markup-list?)
   (interpret-markup-list layout props
     (make-justified-lines-markup-list (cons (make-hspace-markup 0) args))))

%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%
%                     SCORCIATOIE GAMBE E LEGATURE                       %
%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%
sn = \stemNeutral
su = \stemUp
sd = \stemDown
tn = \tieNeutral
slu = \slurUp
sld = \slurDown
sln = \slurNeutral

br = \break
nbr = \noBreak
pb = \pageBreak
npb = \noPageBreak

ignore = \override NoteColumn.ignore-collision = ##t
nignore = \override NoteColumn.ignore-collision = ##f
nht = \once \override NoteHead.transparent = ##t
bfeo = \bassFigureExtendersOff
bfeO = \bassFigureExtendersOn

cofon = { \cadenzaOff \bar "|" \cadenzaOn }
cofn  = { \cadenzaOff \bar "|" \cadenzaOn }

csr = \change Staff = "right"
csl = \change Staff = "left"

manualBeam = #(define-music-function (beg-end) (pair?)
  #{ \once \override Beam.positions = #beg-end #})

#(set-global-staff-size 20)

%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%
%                           ORIENTAMENTI DITA E CORDE                    %
%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%
snu = { \set stringNumberOrientations = #'(up) }
snd = { \set stringNumberOrientations = #'(down) }
snl = { \set stringNumberOrientations = #'(left) }
snr = { \set stringNumberOrientations = #'(right)}

fou = { \set fingeringOrientations = #'(up) }
fod = { \set fingeringOrientations = #'(down) }
fol = { \set fingeringOrientations = #'(left) }
for = { \set fingeringOrientations = #'(right) }

sfou = { \set strokeFingerOrientations = #'(up) }
sfod = { \set strokeFingerOrientations = #'(down) }
sfol = { \set strokeFingerOrientations = #'(left) }
sfor = { \set strokeFingerOrientations = #'(right) }

%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%
%                           DITEGGIATURA MANO DESTRA                     %
%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%
da = \rightHandFinger \markup { \fontsize #5 \normal-text \override #'(baseline-skip . 0.6) \center-column { "^" \italic "a" } }
dm = \rightHandFinger \markup { \fontsize #5 \normal-text \override #'(baseline-skip . 0.6) \center-column { "^" \italic "m" } }
di = \rightHandFinger \markup { \fontsize #5 \normal-text \override #'(baseline-skip . 0.6) \center-column { "^" \italic "i" } }
dp = \rightHandFinger \markup { \fontsize #5 \normal-text \override #'(baseline-skip . 0.6) \center-column { "^" \italic "p" } }
dan = \rightHandFinger \markup { \fontsize #5 \normal-text \italic "a" }
dmn = \rightHandFinger \markup { \fontsize #5 \normal-text \italic "m" }
din = \rightHandFinger \markup { \fontsize #5 \normal-text \italic "i" }
dpn = \rightHandFinger \markup { \fontsize #5 \normal-text \italic "p" }

#(set-global-staff-size 18)

%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%
%                           BARRÈ SPANNER                                %
%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%
barre = #(define-music-function (padding text) (number? string?)
  #{
    \once \override TextSpanner.font-size = #-2
    \once \override TextSpanner.padding = #padding
    \once \override TextSpanner.bound-details.left.text = #text
    \once \override TextSpanner.bound-details.left.padding = #-0.5
    \once \override TextSpanner.bound-details.left-broken.text = \markup { \null }
    \once \override TextSpanner.bound-details.left-broken.padding = #0
    \once \override TextSpanner.font-shape = #'upright
    \once \override TextSpanner.style = #'line
    \once \override TextSpanner.bound-details.left.stencil-align-dir-y = #CENTER
    \once \override TextSpanner.bound-details.right.text = \markup { \draw-line #'(0 . -0.4) }
    \once \override TextSpanner.bound-details.right.padding = #-1.0
    \once \override TextSpanner.bound-details.right-broken.text = \markup { \null }
    \once \override TextSpanner.bound-details.right-broken.padding = #0
  #})

startBarre = \startTextSpan
stopBarre = \stopTextSpan
sa = \startTextSpan
so = \stopTextSpan

%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%
%                     CUSTOM STRING SPANNERS                             %
%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%
string = #(define-music-function (stringnum dirn shorten adjBreak adjEnd)
            (string? number? pair? number? number?)
  #{
    \once \override TextSpanner.bound-details.left.text = \markup \bold { \fontsize #1 \concat { \circle { \finger $stringnum } } }
    \once \override TextSpanner.font-shape = #'upright
    \once \override TextSpanner.direction = #dirn
    \once \override TextSpanner.dash-period = #0.8
    \once \override TextSpanner.dash-fraction = #1.6
    \once \override TextSpanner.thickness = #0.8
    \once \override TextSpanner.bound-details.right.text = \markup { \draw-line #(cons 0 (/ dirn -2)) }
    \once \override TextSpanner.bound-details.left.stencil-align-dir-y = #CENTER
    \once \override TextSpanner.bound-details.left.padding = #(car shorten)
    \once \override TextSpanner.bound-details.right.padding = #(cdr shorten)
    \once \override TextSpanner.bound-details.right-broken.padding = #adjEnd
    \once \override TextSpanner.bound-details.left-broken.X = #adjBreak
    \once \override TextSpanner.bound-details.left-broken.text = ##f
    \once \override TextSpanner.bound-details.right-broken.text = ##t
  #})

stu = { \string "1" #DOWN #'(0.25 . -0.75) #7 #0.5 }
std = { \string "2" #DOWN #'(0.25 . -0.75) #7 #0.5 }
stt = { \string "3" #DOWN #'(0.25 . -0.75) #7 #0.5 }
stq = { \string "4" #DOWN #'(0.25 . -0.75) #7 #0.5 }
stc = { \string "5" #DOWN #'(0.25 . -0.75) #7 #0.5 }
sts = { \string "6" #DOWN #'(0.25 . -0.75) #7 #0.5 }

stuu = { \string "1" #UP #'(0.25 . -0.75) #7 #0.5 }
stdu = { \string "2" #UP #'(0.25 . -0.75) #7 #0.5 }
sttu = { \string "3" #UP #'(0.25 . -0.75) #7 #0.5 }
stqu = { \string "4" #UP #'(0.25 . -0.75) #7 #0.5 }
stcu = { \string "5" #UP #'(0.25 . -0.75) #7 #0.5 }
stsu = { \string "6" #UP #'(0.25 . -0.75) #7 #0.5 }

%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%
%                           GLISSANDO                                    %
%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%
gls = \once \override NoteColumn.glissando-skip = ##t
gt = \override Glissando.breakable = ##T
gl = \glissando
gT = \override Glissando.thickness = #2

chordGlissando = #(define-music-function (mus1 mus2) (ly:music? ly:music?)
  (define (add-glissando musChord)
    (let ((els (ly:music-property musChord 'elements)))
      (ly:music-set-property! musChord 'elements (append els (list (make-music 'GlissandoEvent))))
      musChord))
  (define (get-notes musicChord)
    (filter (lambda(x) (eq? (ly:music-property x 'name) 'NoteEvent))
            (ly:music-property musicChord 'elements)))
  (define (select-note musChord index)
    (let* ((notes (get-notes musChord))
           (non-notes (filter (lambda (x) (not (eq? (ly:music-property x 'name) 'NoteEvent)))
                              (ly:music-property musChord 'elements)))
           (selected-note (list-ref notes index))
           (new-els (cons selected-note non-notes))
           (new-mus (ly:music-deep-copy musChord)))
      (ly:music-set-property! new-mus 'elements new-els)
      new-mus))
  (define (add-glissando-line mus1 mus2 index)
    (context-spec-music
     (context-spec-music
      (make-sequential-music
       (list
        hideNotes
        (make-grob-property-set 'StringNumber 'transparent #t)
        (make-grob-property-set 'NoteColumn 'ignore-collision #t)
        (make-grob-property-set 'Glissando 'thickness 2)
        (add-glissando (select-note mus1 index))
        (select-note mus2 index)))
      'Bottom (symbol->string (gensym)))
     'Staff))
  (let* ((notes1 (get-notes mus1))
         (notes2 (get-notes mus2))
         (note-count (min (length notes1) (length notes2))))
    #{
      \once \override Glissando.minimum-length = #5
      \once \override Glissando.springs-and-rods = #ly:spanner::set-spacing-rods
      \once \override Glissando.thickness = #2
      <<
        \override NoteColumn.ignore-collision = ##t
        { $(add-glissando mus1) $mus2 }
        $(make-simultaneous-music (map (lambda (x) (add-glissando-line mus1 mus2 x)) (iota note-count)))
      >>
      \revert NoteColumn.ignore-collision
    #}))

%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%
%                           SLUR SHAPING                                 %
%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%
#(define ((alter-curve offsets) grob)
   (let ((coords (ly:slur::calc-control-points grob))
         (n 0))
     (define loop (lambda (n)
                    (set-car! (list-ref coords n) (+ (list-ref offsets (* 2 n)) (car (list-ref coords n))))
                    (set-cdr! (list-ref coords n) (+ (list-ref offsets (1+ (* 2 n))) (cdr (list-ref coords n))))
                    (if (< n 3) (loop (1+ n)))))
     (if (null? offsets)
         coords
         (begin (loop n) coords))))

#(define ((shape-slur offsets) grob)
   (let* ((orig (ly:grob-original grob))
          (siblings (if (ly:grob? orig) (ly:spanner-broken-into orig) '() ))
          (total-found (length siblings)))
     (if (>= total-found 2)
         (let loop ((n 0))
           (if (eq? (list-ref siblings n) grob)
               ((alter-curve (list-ref offsets n)) grob)
               (if (< n total-found)
                   (loop (1+ n))
                   ((alter-curve '()) grob))))
         ((alter-curve offsets) grob))))

shapeSlur = #(define-music-function (offsets) (list?)
  #{ \once \override Slur.control-points = #(shape-slur offsets) #})

%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%
%                    MERGE RESTS (UNIONE PAUSE POLIFONICHE)              %
%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%
#(define (rest-score r)
   (let ((score 0)
         (yoff (ly:grob-property-data r 'Y-offset))
         (sp (ly:grob-property-data r 'staff-position)))
     (if (number? yoff)
         (set! score (+ score 2))
         (if (eq? yoff 'calculation-in-progress)
             (set! score (- score 3))))
     (and (number? sp)
          (<= 0 2 sp)
          (set! score (+ score 2))
          (set! score (- score (abs (- 1 sp)))))
     score))

#(define (merge-rests-on-positioning grob)
   (let* ((can-merge #f)
          (elts (ly:grob-object grob 'elements))
          (num-elts (and (ly:grob-array? elts) (ly:grob-array-length elts)))
          (two-voice? (= num-elts 2)))
     (if two-voice?
         (let* ((v1-grob (ly:grob-array-ref elts 0))
                (v2-grob (ly:grob-array-ref elts 1))
                (v1-rest (ly:grob-object v1-grob 'rest))
                (v2-rest (ly:grob-object v2-grob 'rest)))
           (and
            (ly:grob? v1-rest)
            (ly:grob? v2-rest)
            (let* ((v1-duration-log (ly:grob-property v1-rest 'duration-log))
                   (v2-duration-log (ly:grob-property v2-rest 'duration-log))
                   (v1-dot (ly:grob-object v1-rest 'dot))
                   (v2-dot (ly:grob-object v2-rest 'dot))
                   (v1-dot-count (and (ly:grob? v1-dot) (ly:grob-property v1-dot 'dot-count -1)))
                   (v2-dot-count (and (ly:grob? v2-dot) (ly:grob-property v2-dot 'dot-count -1))))
              (set! can-merge
                    (and (number? v1-duration-log) (number? v2-duration-log)
                         (= v1-duration-log v2-duration-log) (eq? v1-dot-count v2-dot-count)))
              (if can-merge
                  (let* ((keep-v1? (>= (rest-score v1-rest) (rest-score v2-rest)))
                         (rest-to-keep (if keep-v1? v1-rest v2-rest))
                         (dot-to-kill (if keep-v1? v2-dot v1-dot)))
                    (ly:grob-suicide! (if keep-v1? v2-rest v1-rest))
                    (if (ly:grob? dot-to-kill) (ly:grob-suicide! dot-to-kill))
                    (ly:grob-set-property! rest-to-keep 'direction 0)
                    (ly:rest::y-offset-callback rest-to-keep)))))))
     (if can-merge #t (ly:rest-collision::calc-positioning-done grob))))

#(define merge-multi-measure-rests-on-Y-offset
   (let ((table (make-weak-key-hash-table)))
     (lambda (grob)
       (let* ((ssymb (ly:grob-object grob 'staff-symbol))
              (nmcol (ly:grob-parent grob X))
              (ssymb-hash (or (hash-ref table ssymb)
                              (hash-set! table ssymb (make-hash-table))))
              (othergrob (hash-ref ssymb-hash nmcol)))
         (if (ly:grob? othergrob)
             (begin
              (ly:grob-suicide! othergrob)
              (hash-remove! ssymb-hash nmcol)
              0)
             (begin
              (hash-set! ssymb-hash nmcol grob)
              (ly:staff-symbol-referencer::callback grob)))))))

mergeRestsOn = {
  \override Staff.RestCollision.positioning-done = #merge-rests-on-positioning
  \override Staff.MultiMeasureRest.Y-offset = #merge-multi-measure-rests-on-Y-offset
}

mergeRestsOff = {
  \revert Staff.RestCollision.positioning-done
  \revert Staff.MultiMeasureRest.Y-offset
}

mergeRests = \with {
  \override RestCollision.positioning-done = #merge-rests-on-positioning
  \override MultiMeasureRest.Y-offset = #merge-multi-measure-rests-on-Y-offset
}
\layout {
  \context {
    \Staff
    \override Fingering.add-stem-support = ##t
    \override Fingering.padding = #0.8
    \override Fingering.avoid-slur = #'outside
    \override StringNumber.add-stem-support = ##t
    \override StringNumber.padding = #0.8
    \override StringNumber.avoid-slur = #'outside
    \override Fingering.padding = #0.6
    \override StringNumber.padding = #2.0
    \override StrokeFinger.padding = #0.6
    \override Fingering.font-size = #-3
    \override Fingering.font-series = #'normal
    \override StringNumber.font-size = #-4
    \override StrokeFinger.add-stem-support = ##t
    \override StrokeFinger.padding = #0.8
    \override StrokeFinger.avoid-slur = #'outside
  }
}

ditaDX = {
  \voiceOne
  \set fingeringOrientations = #'(right)
  \set stringNumberOrientations = #'(right)
  \set strokeFingerOrientations = #'(up)
  \override StringNumber.X-offset = #4.5
}

ditaSX = {
  \voiceTwo
  \set fingeringOrientations = #'(left)
  \set stringNumberOrientations = #'(left)
  \set strokeFingerOrientations = #'(down)
  \override Fingering.X-offset = #-1.0
  \override StringNumber.X-offset = #-3.5
}

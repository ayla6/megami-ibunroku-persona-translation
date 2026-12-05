;; WEAK and RESIST marks (base option affinity-marks): the hooks for
;; slps_005.00/affinity_marks.asm.
;;
;; The six calls of BtlApplyAffinity (0x80094278) that decide a hit's damage
;; load the target's resist byte into a2 just before the call; each now passes
;; the byte's address and calls affinity_note. The other seven calls are not
;; hits: five weigh targets for the AI (decomp ailmad.c, ailcounter.c), one
;; asks whether a target can be pierced (0x800C559C) and one works out a
;; freeze chance (0x800C64C0).

.org 0x800B09F4
    addiu   a2, at, 0
    jal     affinity_note
.org 0x800B3FB4
    addiu   a2, s2, BTL_ACTOR_RESIST
    jal     affinity_note
.org 0x800B5EA4
    addiu   a2, at, 0
    jal     affinity_note
.org 0x800C3CF0
    addiu   a2, s0, BTL_ACTOR_RESIST
.org 0x800C3D10
    jal     affinity_note
.org 0x800C4B20
    addiu   a2, s1, BTL_ACTOR_RESIST
.org 0x800C4B40
    jal     affinity_note
.org 0x800C5C20
    addiu   a2, s1, BTL_ACTOR_RESIST
.org 0x800C5C40
    jal     affinity_note

.org BTL_SPAWN_NUMBER_RET
    j       affinity_mark
    move    v0, a2

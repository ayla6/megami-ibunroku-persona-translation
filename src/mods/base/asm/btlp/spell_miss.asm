;; The ordinary spell finish otherwise advances silently on a failed hit.
.org 0x800c5b04
    jal BATTLE_MISS_CODE

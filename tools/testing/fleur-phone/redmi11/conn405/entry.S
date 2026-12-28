// SPDX-License-Identifier: GPL-2.0-only
// bt411_read has already saved LR and has an aligned stack. At 0x78d0
// x1 holds seq. x19-x25 are callee-saved. Restore x1 for the comparison.
.text
.global gps_rx_entry
.type gps_rx_entry, %function
gps_rx_entry:
    mov x0, x22
    mov w2, w20
    mov x3, x24
    mov w4, w25
    bl gps_rx_window
    ubfx x1, x21, #3, #3
    b gps_rx_compare
.size gps_rx_entry, .-gps_rx_entry
.section .note.GNU-stack,"",%progbits
// Preserve the PAC feature note of the original compilation units.
.section .note.gnu.property,"a"
.balign 8
.long 4,16,5
.asciz "GNU"
.long 0xc0000000,4,2,0

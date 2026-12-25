# Functional uart_platform template, nanoseconds. Resolve pin collections from the
# mapped cell names in the integration flow before sourcing this file.
# Launch clock pins include clock-to-Q in the flight-time budget.
foreach variable {PCLK_PERIOD SCLK_PERIOD REQ_D0 ACK_D0 IRQ_D0 RX_META_D CMD_CK LOCAL_CMD_D RESP_CK RESULT_D} {
    if {![info exists $variable] || ![llength [set $variable]]} {
        error "Missing collection or period: $variable"
    }
}
foreach period [list $PCLK_PERIOD $SCLK_PERIOD] {
    if {![regexp {^[0-9]+([.][0-9]+)?$} $period] || $period <= 0} {error "Invalid clock period"}
}
# Select shared only after verifying the wake and IR input chains were merged.
if {![info exists RX_SHARED]} {set RX_SHARED 0}
if {$RX_SHARED ni {0 1}} {error "Invalid RX_SHARED"}
set rx_width [expr {11 - $RX_SHARED}]
foreach {pins width} [list REQ_D0 1 ACK_D0 1 IRQ_D0 1 RX_META_D $rx_width CMD_CK 24 LOCAL_CMD_D 24 RESP_CK 9 RESULT_D 9] {
    foreach pin [set $pins] {
        if {[string trim $pin] eq ""} {error "Empty pin: $pins"}
    }
    if {[llength [set $pins]] != $width || [llength [lsort -unique [set $pins]]] != $width} {error "Incorrect width: $pins"}
}
# Shared or duplicate endpoints indicate a broken binding, including stale renames.
set endpoints [concat $CMD_CK $RESP_CK $REQ_D0 $ACK_D0 $IRQ_D0 $RX_META_D $LOCAL_CMD_D $RESULT_D]
if {[llength [lsort -unique $endpoints]] != [llength $endpoints]} {error "Overlapping endpoints"}
create_clock -name PCLK -period $PCLK_PERIOD [get_ports pclk]
create_clock -name SCLK -period $SCLK_PERIOD [get_ports sclk]
set_case_analysis 0 [get_ports test_en]
foreach pinset [list $REQ_D0 $ACK_D0 $IRQ_D0 $RX_META_D] {
    set_false_path -to $pinset
}
# The transfers are bundled with synchronized toggles. Keep physical flight
# time below one receiving cycle. Never group PCLK and SCLK as false paths.
set_max_delay $SCLK_PERIOD -from $CMD_CK -to $LOCAL_CMD_D
set_max_delay $PCLK_PERIOD -from $RESP_CK -to $RESULT_D
set_false_path -hold -from $CMD_CK -to $LOCAL_CMD_D
set_false_path -hold -from $RESP_CK -to $RESULT_D
# Integration owns IO budgets, uncertainty, reset recovery/removal and test mode.

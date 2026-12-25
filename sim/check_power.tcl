# Check this single-supply UPF subset and SDC interface using Tcl parsing.
# No placement, voltage propagation, or electrical checks are performed.
set calls {}
proc record {cmd args} {
    global calls
    lappend calls [linsert $args 0 $cmd]
    return [lindex $args end]
}
proc check {ok} {
    if {![uplevel 1 [list expr $ok]]} {error "contract mismatch in $ok"}
}
proc parse_file {file commands} {
    global calls
    set calls {}
    set child [interp create -safe]
    foreach cmd $commands {interp alias $child $cmd {} record $cmd}
    set f [open $file r]
    set script [read $f]
    close $f
    $child eval $script
    interp delete $child
}
parse_file [lindex $argv 0] {upf_version create_power_domain create_supply_port create_supply_net connect_supply_net set_domain_supply_net add_port_state create_pst add_pst_state}
check {[llength $calls]==13}
check {[lindex $calls 0] eq {upf_version 2.1} && [lindex $calls 1] eq {create_power_domain PD_UART -include_scope}}
foreach n {VDD VSS} {
    check {[list create_supply_port $n -domain PD_UART -direction in] in $calls}
    check {[list create_supply_net $n -domain PD_UART] in $calls}
    check {[list connect_supply_net $n -ports $n] in $calls}
}
check {{set_domain_supply_net PD_UART -primary_power_net VDD -primary_ground_net VSS} in $calls}
check {{add_port_state VDD -state {ON 1.20}} in $calls && {add_port_state VSS -state {GROUND 0.0}} in $calls}
check {{create_pst UART_PST -supplies {VDD VSS}} in $calls}
check {{add_pst_state RUN -pst UART_PST -state {ON GROUND}} in $calls}
if {[llength $argv]>1} {
    parse_file [lindex $argv 1] {create_clock set_clock_uncertainty get_ports get_clocks all_outputs set_input_delay set_output_delay set_input_transition set_load set_false_path}
    set inputs {psel penable pwrite paddr* pwdata* dma_tx_ack_n dma_rx_ack_n sleep_req wake_req test_en}
    foreach kind {-min -max} delay {0 0.5} {
        check {[list set_input_delay $kind $delay -clock PCLK $inputs] in $calls}
    }
    check {[list set_input_transition 0.1 $inputs] in $calls}
    check {{set_false_path -from {uart_rx cts_n dsr_n ri_n dcd_n}} in $calls}
}
puts POWER_INTENT_PASS

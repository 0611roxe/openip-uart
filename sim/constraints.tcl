# Exercise the template as Tcl with mock endpoints. No delay engine is invoked.
proc check {expr} {
    if {![uplevel 1 [list expr $expr]]} {error "Failed constraint check $expr"}
}
proc pins {name n} {
    set ans {}
    for {set i 0} {$i < $n} {incr i} {lappend ans $name$i}
    return $ans
}
proc record {op args} {
    global calls
    lappend calls [linsert $args 0 $op]
}
proc apply_template {shared overrides} {
    global calls
    set calls {}
    set child [interp create -safe]
    try {
        foreach op {create_clock set_case_analysis set_max_delay set_false_path} {
            interp alias $child $op {} record $op
        }
        $child eval {proc get_ports {names} {return $names}}
        set vars [dict create PCLK_PERIOD 7 SCLK_PERIOD 13 REQ_D0 req ACK_D0 ack IRQ_D0 irq \
                  RX_META_D [pins rx [expr {11-$shared}]] CMD_CK [pins tx 24] LOCAL_CMD_D [pins local 24] \
                  RESP_CK [pins rsp 9] RESULT_D [pins ret 9]]
        if {$shared} {dict set vars RX_SHARED $shared}
        dict for {key value} [dict merge $vars $overrides] {
            $child eval [list set $key $value]
        }
        set f [open platform.sdc r]
        set src [read $f]
        close $f
        $child eval $src
    } finally {
        interp delete $child
    }
}
set straps [expr {[file exists rtl/uart_mbist.sv] ? "test_en mbist_mode mbist_start" : "test_en"}]
foreach mode {0 1} {
    apply_template $mode {}
    set expected [list {create_clock -name PCLK -period 7 pclk} {create_clock -name SCLK -period 13 sclk} \
        [list set_case_analysis 0 $straps] {set_false_path -to req} {set_false_path -to ack} \
        {set_false_path -to irq} [list set_false_path -to [pins rx [expr {11-$mode}]]] \
        [list set_max_delay 13 -from [pins tx 24] -to [pins local 24]] \
        [list set_max_delay 7 -from [pins rsp 9] -to [pins ret 9]] \
        [list set_false_path -hold -from [pins tx 24] -to [pins local 24]] \
        [list set_false_path -hold -from [pins rsp 9] -to [pins ret 9]]]
    check {$calls eq $expected}
}
set rejected 0
foreach invalid [list {PCLK_PERIOD 0} {SCLK_PERIOD bad} {REQ_D0 {}} {ACK_D0 req} \
        {IRQ_D0 {{ }}} {RX_SHARED 1} {RX_SHARED 2} [list RX_META_D [pins rx 10]] \
        [list LOCAL_CMD_D [pins tx 24]] [list RESULT_D [pins ret 8]] \
        [list RESP_CK [lrepeat 9 rsp]]] {
    check {[catch {apply_template 0 $invalid}] == 1 && [llength $calls] == 0}
    incr rejected
}
puts "SDC_TEMPLATE_PASS rejected=$rejected"

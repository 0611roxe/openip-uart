// A complete host example using the same pin-level APB master as the regression.
#define AUDIT_CLIENT
#include "../verification/bus.cpp"
extern "C" int send_character(uart_device *, uint32_t, uint8_t);

int main(int argc, char **argv) {
    Verilated::commandArgs(argc,argv);
    Test master;
    master.reset();
    uart_device uart{{&master, Test::checked}, Test::lock, Test::unlock, 0};
    CHECK(send_character(&uart,100000000,0x55)==UART_OK);
    CHECK(master.beat(3)==3);
    // Wire the external TX pad back to RX, one simulation tick at a time.
    for (int i=0; i<12000; ++i) {
        master.d.uart_rx = master.d.uart_tx;
        master.cycle();
    }
    uart_sample sample{};
    CHECK(uart_safe_get(&uart,&sample)==UART_OK);
    CHECK(sample.data==0x55 && (sample.status & 31)==1);
    std::printf("LOOPBACK_PASS 115200 8N1 RX=0x%02x\n",sample.data);
    master.d.final();
}

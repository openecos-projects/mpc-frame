#include "VFrameTop.h"
#include "verilated.h"

#if VM_TRACE
#include "verilated_fst_c.h"
#endif

#include <algorithm>
#include <cstdint>
#include <cstdlib>
#include <fstream>
#include <iostream>
#include <memory>
#include <string>
#include <vector>

namespace {
std::vector<std::uint8_t> flash_image;
std::vector<std::uint64_t> gpio_expect_values;
std::string uart_stop_text;
std::string uart_fail_text;
std::string uart_seen_text;
std::uint64_t gpio_expect_mask = 0xf;
std::size_t gpio_expect_index = 0;
bool gpio_expect_matched = false;
bool uart_stop_matched = false;
bool uart_fail_matched = false;

std::string plusarg_value(const char* prefix, int argc, char** argv) {
  const std::string key(prefix);
  for (int index = 1; index < argc; ++index) {
    const std::string arg(argv[index]);
    if (arg.rfind(key, 0) == 0) {
      return arg.substr(key.size());
    }
  }
  return {};
}

std::uint64_t plusarg_u64(const char* prefix, std::uint64_t fallback,
                          int argc, char** argv) {
  const std::string value = plusarg_value(prefix, argc, argv);
  if (value.empty()) {
    return fallback;
  }
  char* end = nullptr;
  const auto parsed = std::strtoull(value.c_str(), &end, 0);
  if (end == value.c_str() || *end != '\0') {
    std::cerr << "Invalid integer plusarg " << prefix << value << '\n';
    std::exit(2);
  }
  return parsed;
}

std::vector<std::uint64_t> plusarg_u64_list(const char* prefix,
                                             int argc, char** argv) {
  const std::string value = plusarg_value(prefix, argc, argv);
  std::vector<std::uint64_t> result;
  std::size_t start = 0;
  while (!value.empty() && start <= value.size()) {
    const auto end = value.find(',', start);
    const auto token = value.substr(start, end - start);
    char* parse_end = nullptr;
    const auto parsed = std::strtoull(token.c_str(), &parse_end, 0);
    if (parse_end == token.c_str() || *parse_end != '\0') {
      std::cerr << "Invalid integer list plusarg " << prefix << value << '\n';
      std::exit(2);
    }
    result.push_back(parsed);
    if (end == std::string::npos) {
      break;
    }
    start = end + 1;
  }
  return result;
}

class UartRxDriver {
 public:
  UartRxDriver(std::string input, std::uint64_t start_cycle, std::uint64_t bit_cycles)
      : input_(std::move(input)), start_cycle_(start_cycle), bit_cycles_(bit_cycles) {}

  int level(std::uint64_t cycle) const {
    if (input_.empty() || cycle < start_cycle_) {
      return 1;
    }
    const auto bit_index = (cycle - start_cycle_) / bit_cycles_;
    const auto frame = bit_index / 10;
    const auto bit = bit_index % 10;
    if (frame >= input_.size() || bit == 9) {
      return 1;
    }
    if (bit == 0) {
      return 0;
    }
    return (static_cast<std::uint8_t>(input_[frame]) >> (bit - 1)) & 1U;
  }

 private:
  std::string input_;
  std::uint64_t start_cycle_;
  std::uint64_t bit_cycles_;
};

bool load_flash_image(const std::string& path) {
  std::ifstream file(path, std::ios::binary);
  if (!file) {
    return false;
  }
  flash_image.assign(std::istreambuf_iterator<char>(file),
                     std::istreambuf_iterator<char>());
  return true;
}

void set_frame_bit(VFrameTop* top, std::uint32_t bit, bool value) {
  const std::uint32_t word = bit / 32;
  const std::uint32_t mask = 1U << (bit % 32);
  if (value) {
    top->user_io[word] |= mask;
  } else {
    top->user_io[word] &= ~mask;
  }
}

constexpr unsigned gpio_count = 61;
constexpr std::uint32_t gpio_pad(std::uint32_t bit) {
  return bit < 54 ? bit + 19 : bit - 54;
}

void drive_inputs(VFrameTop* top, int uart_rx, std::uint64_t gpio_in,
                  std::uint64_t gpio_drive) {
  set_frame_bit(top, 7, uart_rx != 0);
  // Reset-time strap drivers take precedence over the GPIO stimulus.
  constexpr unsigned straps = SLOT_MHZ == 100 ? 0x1103 : 0;
  if (top->reset) {
    for (unsigned i = 0; i < 7; ++i) set_frame_bit(top, i, false);
    for (unsigned i = 0; i < 13; ++i) {
      set_frame_bit(top, 60 + i, (straps >> i) & 1U);
    }
  }
  for (std::uint32_t gpio_bit = 0; gpio_bit < gpio_count; ++gpio_bit) {
    if (top->reset && gpio_bit >= 41) continue;
    if (((gpio_drive >> gpio_bit) & 1ULL) != 0) {
      set_frame_bit(top, gpio_pad(gpio_bit), ((gpio_in >> gpio_bit) & 1ULL) != 0);
    }
  }
}

std::uint64_t sample_gpio(const VFrameTop* top) {
  std::uint64_t value = 0;
  for (std::uint32_t gpio_bit = 0; gpio_bit < gpio_count; ++gpio_bit) {
    const std::uint32_t frame_bit = gpio_pad(gpio_bit);
    value |= static_cast<std::uint64_t>(
                 (top->user_io[frame_bit / 32] >> (frame_bit % 32)) & 1U)
             << gpio_bit;
  }
  return value;
}

void record_gpio(const VFrameTop* top) {
  if (gpio_expect_values.empty() || gpio_expect_matched) {
    return;
  }
  if ((top->gpio_drive_valid & gpio_expect_mask) != gpio_expect_mask) {
    return;
  }
  if ((sample_gpio(top) & gpio_expect_mask) !=
      (gpio_expect_values[gpio_expect_index] & gpio_expect_mask)) {
    return;
  }
  gpio_expect_matched = ++gpio_expect_index >= gpio_expect_values.size();
}

void record_uart(std::uint8_t byte) {
  uart_seen_text.push_back(static_cast<char>(byte));
  const auto keep = std::max(uart_stop_text.size(), uart_fail_text.size());
  if (uart_seen_text.size() > keep) {
    uart_seen_text.erase(0, uart_seen_text.size() - keep);
  }
  if (!uart_stop_text.empty() && uart_seen_text.size() >= uart_stop_text.size()) {
    uart_stop_matched |= uart_seen_text.compare(
        uart_seen_text.size() - uart_stop_text.size(), uart_stop_text.size(),
        uart_stop_text) == 0;
  }
  if (!uart_fail_text.empty() && uart_seen_text.size() >= uart_fail_text.size()) {
    uart_fail_matched = uart_seen_text.compare(
        uart_seen_text.size() - uart_fail_text.size(), uart_fail_text.size(),
        uart_fail_text) == 0;
  }
}

// Decode 8N1 directly from FrameTop.user_io[8] at the nominal board baud.
// Use the middle of each bit, independently of the firmware's divisor.
class UartMonitor {
 public:
  explicit UartMonitor(std::uint64_t cycles) : cycles_(cycles) {}

  void sample(bool high) {
    if (remaining_ == 0) {
      if (previous_ && !high) {
        remaining_ = cycles_ / 2;
        bit_ = 0;
        byte_ = 0;
      }
    } else if (--remaining_ == 0) {
      if (bit_ == 0 && high) {
        failed = true;
      } else if (bit_ == 9) {
        if (high) record_uart(byte_);
        else failed = true;
      } else {
        if (bit_ != 0 && high) byte_ |= 1u << (bit_ - 1);
        ++bit_;
        remaining_ = cycles_;
      }
    }
    previous_ = high;
  }

  bool failed = false;

 private:
  std::uint64_t cycles_;
  std::uint64_t remaining_ = 0;
  unsigned bit_ = 0;
  std::uint8_t byte_ = 0;
  bool previous_ = false;
};

bool all_conditions_matched() {
  if (uart_stop_text.empty() && gpio_expect_values.empty()) {
    return false;
  }
  return (uart_stop_text.empty() || uart_stop_matched) &&
         (gpio_expect_values.empty() || gpio_expect_matched);
}
}  // namespace

extern "C" void flash_read(int addr, int* data) {
  std::uint32_t word = 0;
  if (addr >= 0) {
    const auto base = static_cast<std::size_t>(addr);
    for (std::size_t byte = 0; byte < 4; ++byte) {
      if (base + byte < flash_image.size()) {
        word |= static_cast<std::uint32_t>(flash_image[base + byte]) << (8 * byte);
      }
    }
  }
  *data = static_cast<int>(word);
}

extern "C" void debug(int, int) {}

extern "C" void ebreak(int) {
  Verilated::gotFinish(true);
}

int main(int argc, char** argv) {
  std::cout << std::unitbuf;
  auto context = std::make_unique<VerilatedContext>();
  context->commandArgs(argc, argv);

  const auto bootrom = plusarg_value("+bootrom=", argc, argv);
  const auto wave = plusarg_value("+wave=", argc, argv);
  const auto uart_input = plusarg_value("+uart-in=", argc, argv);
  uart_stop_text = plusarg_value("+uart-stop-text=", argc, argv);
  uart_fail_text = plusarg_value("+uart-fail-text=", argc, argv);
  const auto max_cycles = plusarg_u64("+max-cycles=", 3000000, argc, argv);
  const auto uart_start = plusarg_u64("+uart-start-cycle=", 10000, argc, argv);
  const auto gpio_in = plusarg_u64("+gpio-in=", 0, argc, argv);
  const auto gpio_drive = plusarg_u64("+gpio-drive=", 0, argc, argv);
  gpio_expect_mask = plusarg_u64("+gpio-expect-mask=", 0xf, argc, argv);
  gpio_expect_values = plusarg_u64_list("+gpio-expect=", argc, argv);

  if (uart_stop_text.empty() && gpio_expect_values.empty()) {
    std::cerr << "SIM FAIL: set +uart-stop-text or +gpio-expect for acceptance\n";
    return 2;
  }
  constexpr auto gpio_mask = (1ULL << gpio_count) - 1;
  if (gpio_drive & ~gpio_mask) {
    std::cerr << "SIM FAIL: GPIO drive exceeds bonded bits\n";
    return 2;
  }
  if (!gpio_expect_values.empty() &&
      (gpio_expect_mask == 0 || (gpio_expect_mask & ~gpio_mask) || (gpio_expect_mask & gpio_drive))) {
    std::cerr << "SIM FAIL: GPIO mask must select bonded bits without external drive\n";
    return 2;
  }
  if (!load_flash_image(bootrom)) {
    std::cerr << "Boot ROM image not found: " << bootrom << '\n';
    return 2;
  }
  std::cout << "Boot ROM image: " << bootrom << " (" << flash_image.size()
            << " bytes)\nMax cycles: " << max_cycles << '\n';

  auto top = std::make_unique<VFrameTop>(context.get());
  const auto clock_mhz = plusarg_u64("+clock-mhz=", 50, argc, argv);
  const auto baud = plusarg_u64("+baud=", 115200, argc, argv);
  if (!baud || !clock_mhz || baud > clock_mhz * 1000000 / 16) {
    std::cerr << "Invalid UART clock or baud rate\n";
    return 2;
  }
  const auto bit_cycles = (clock_mhz * 1000000 + baud / 2) / baud;
  UartRxDriver uart_rx(uart_input, uart_start, bit_cycles);
  UartMonitor uart_tx(bit_cycles);

#if VM_TRACE
  std::unique_ptr<VerilatedFstC> trace;
  if (!wave.empty()) {
    context->traceEverOn(true);
    trace = std::make_unique<VerilatedFstC>();
    top->trace(trace.get(), 99);
    trace->open(wave.c_str());
  }
#endif

  // The testbench precision is 1 ps. Evaluate scheduled PLL and device
  // events before the next board transition, including their FST timestamps.
  const std::uint64_t half_period = 500000 / clock_mhz;
  if (!half_period || half_period * clock_mhz != 500000) {
    std::cerr << "SIM FAIL: board half period must be integral in ps\n";
    return 2;
  }
  std::uint64_t last_slot_edge = 0;
  bool slot_high = false;
  bool bad_period = false;
  auto evaluate = [&](int rx) {
    // eval() resolves inouts back into the same Verilator array. Restore
    // external drivers for every event, including events between pad edges.
    drive_inputs(top.get(), rx, gpio_in, gpio_drive);
    top->eval();
    if (top->slot_clock && !slot_high) {
      const auto now = context->time();
      if (last_slot_edge && now - last_slot_edge != 1000000 / SLOT_MHZ) {
        std::cerr << "SIM FAIL: slot period " << now - last_slot_edge << " ps\n";
        bad_period = true;
      }
      last_slot_edge = now;
      record_gpio(top.get());
    }
    slot_high = top->slot_clock;
#if VM_TRACE
    if (trace) trace->dump(context->time());
#endif
  };

  for (std::uint64_t cycle = 0;
       cycle < max_cycles && !context->gotFinish() && !all_conditions_matched() &&
       !uart_fail_matched && !uart_tx.failed && !bad_period;
       ++cycle) {
    top->reset = cycle < 20;
    const int rx = uart_rx.level(cycle);
    for (int high : {0, 1}) {
      top->clock = high;
      evaluate(rx);
      if (high) uart_tx.sample((top->user_io[0] >> 8) & 1U);
      const auto next_edge = context->time() + half_period;
      while (top->eventsPending() && top->nextTimeSlot() < next_edge) {
        context->time(top->nextTimeSlot());
        evaluate(rx);
      }
      context->time(next_edge);
    }
  }

  top->final();
#if VM_TRACE
  if (trace) trace->close();
#endif

  if (bad_period) return 1;
  if (uart_tx.failed) {
    std::cerr << "SIM FAIL: UART TX framing error at " << context->time() << " ticks\n";
    return 1;
  }
  if (uart_fail_matched || (!uart_stop_text.empty() && !uart_stop_matched) ||
      (!gpio_expect_values.empty() && !gpio_expect_matched)) {
    std::cerr << "SIM FAIL: acceptance condition not met at " << context->time()
              << " ticks\n";
    return 1;
  }
  std::cout << "SIM PASS: acceptance conditions observed at " << context->time()
            << " ticks\n";
  return 0;
}

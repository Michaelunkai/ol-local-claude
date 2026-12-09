// Tiny dependency-free test runner. Prints "N tests passed" and exits non-zero on any failure.
#include "store.hpp"

#include <cstdio>
#include <string>

using __APP_IDENT__::Store;

static int g_failures = 0;

#define CHECK(cond)                                                              \
    do {                                                                         \
        if (!(cond)) {                                                           \
            ++g_failures;                                                        \
            std::fprintf(stderr, "  CHECK failed at line %d: %s\n", __LINE__, #cond); \
        }                                                                        \
    } while (0)

static void test_add_assigns_increasing_ids_and_trims() {
    Store s;
    CHECK(s.add("  milk  ") == 1);
    CHECK(s.add("eggs") == 2);
    CHECK(s.tasks().size() == 2);
    CHECK(s.tasks()[0].text == "milk");
    CHECK(s.open_count() == 2);
}

static void test_add_rejects_blank_text() {
    Store s;
    CHECK(s.add("") == 0);
    CHECK(s.add("   \t ") == 0);
    CHECK(s.tasks().empty());
}

static void test_mark_done_flags_only_known_ids() {
    Store s;
    s.add("write report");
    CHECK(s.mark_done(1));
    CHECK(s.tasks()[0].done);
    CHECK(s.open_count() == 0);
    CHECK(!s.mark_done(99));
}

static void test_serialize_round_trip_keeps_state_and_next_id() {
    Store s;
    s.add("first");
    s.add("second");
    s.mark_done(1);
    Store loaded = Store::parse(s.serialize());
    CHECK(loaded.tasks().size() == 2);
    CHECK(loaded.tasks()[0].done);
    CHECK(!loaded.tasks()[1].done);
    CHECK(loaded.tasks()[1].text == "second");
    CHECK(loaded.add("third") == 3);
}

static void test_parse_skips_broken_lines() {
    Store s = Store::parse("garbage line\nx\t0\tbad id\n4\t1\tkept\n\n");
    CHECK(s.tasks().size() == 1);
    CHECK(s.tasks()[0].id == 4);
    CHECK(s.tasks()[0].text == "kept");
    CHECK(s.add("next") == 5);
}

struct Case {
    const char* name;
    void (*fn)();
};

int main() {
    const Case cases[] = {
        {"add assigns increasing ids and trims", test_add_assigns_increasing_ids_and_trims},
        {"add rejects blank text", test_add_rejects_blank_text},
        {"mark_done flags only known ids", test_mark_done_flags_only_known_ids},
        {"serialize round trip keeps state and next id", test_serialize_round_trip_keeps_state_and_next_id},
        {"parse skips broken lines", test_parse_skips_broken_lines},
    };
    const int total = static_cast<int>(sizeof(cases) / sizeof(cases[0]));
    int failed = 0;
    for (const Case& c : cases) {
        const int before = g_failures;
        c.fn();
        if (g_failures == before) {
            std::printf("ok    %s\n", c.name);
        } else {
            std::printf("FAIL  %s\n", c.name);
            ++failed;
        }
    }
    if (failed == 0) {
        std::printf("%d tests passed\n", total);
        return 0;
    }
    std::printf("%d of %d tests FAILED\n", failed, total);
    return 1;
}

# SPDX-License-Identifier: MIT
# streamfft: cocotb simulation and lint.
#
#   make venv              create .venv with the pinned test requirements
#   make test              run every suite
#   make lint              Verilator lint
#   make test_fftv_exact   run one suite

SIM ?= verilator
TOPLEVEL_LANG ?= verilog

PYTHON ?= python3.11
VENV ?= $(CURDIR)/.venv
COCOTB_CONFIG ?= $(VENV)/bin/cocotb-config
override PYTHON_BIN := $(VENV)/bin/python

RTL := $(CURDIR)/rtl
export PYTHONPATH := $(CURDIR)/test:$(CURDIR)/model:$(PYTHONPATH)

ifeq ($(SIM),verilator)
EXTRA_ARGS += --no-timing -Wno-ASCRANGE -Wno-CASEINCOMPLETE -Wno-UNOPTFLAT
ifeq ($(WAVES),1)
EXTRA_ARGS += --trace --trace-underscore
endif
endif

R2   = $(RTL)/sdf_delay.v $(RTL)/fft2_sdf.v
R8   = $(R2) $(RTL)/fft8_sdf.v
SDF  = $(RTL)/sdf_delay.v $(RTL)/sdf_bf2.v $(RTL)/cmul_pipe.v \
       $(RTL)/sdf_r4t.v $(RTL)/twiddle_rom.v
FFTV = $(SDF) $(RTL)/twiddle_half.v $(RTL)/sdf_r2v.v $(RTL)/fftv_sdf.v
ENG  = $(FFTV) $(RTL)/fft_switch_ctrl.v $(RTL)/fft_engine.v
F128 = $(R8) $(RTL)/fft32_sdf.v $(RTL)/fft128_sdf.v

# $(call suite,name,top,sources,module,generics,testcase)
define suite
SUITES += test_$(1)
.PHONY: test_$(1)
test_$(1):
	$$(MAKE) sim SIM_BUILD=build/$(1) TOPLEVEL=$(2) \
		COCOTB_RESULTS_FILE=build/$(1)/results.xml \
		VERILOG_SOURCES="$(3)" COCOTB_TEST_MODULES=$(4) \
		EXTRA_ARGS="$$(EXTRA_ARGS) $(5)" $(if $(6),COCOTB_TESTCASE=$(6))
endef

$(eval $(call suite,sdf_bf2,sdf_bf2,$(RTL)/sdf_delay.v $(RTL)/sdf_bf2.v,test_sdf_bf2))
$(eval $(call suite,fft2_sdf,fft2_sdf,$(R2),test_fft2_sdf))
$(eval $(call suite,fft8_sdf,fft8_sdf,$(R8),test_fft8_sdf))
$(eval $(call suite,fft16_sdf,fft16_sdf,$(SDF) $(RTL)/fft16_sdf.v,test_fft16_sdf))
$(eval $(call suite,fft32_sdf,fft32_sdf,$(R8) $(RTL)/fft32_sdf.v,test_fft32_sdf))
$(eval $(call suite,fft32p_sdf,fft32p_sdf,$(SDF) $(RTL)/fft2_sdf.v $(RTL)/fft32p_sdf.v,test_fft32p_sdf))
$(eval $(call suite,fft64_sdf,fft64_sdf,$(SDF) $(RTL)/fft64_sdf.v,test_fft64_sdf))
$(eval $(call suite,fft128_sdf,fft128_sdf,$(F128),test_fft128_sdf))
$(eval $(call suite,fft128_headroom,fft128_sdf,$(F128),test_fft128_headroom,-GOUT_W=24))
$(eval $(call suite,fft4096_sdf,fft4096_sdf,$(SDF) $(RTL)/fft4096_sdf.v,test_fft4096_sdf))
$(eval $(call suite,fft4096_cmul3,fft4096_sdf,$(SDF) $(RTL)/fft4096_sdf.v,test_fft4096_sdf,-GCMUL3=1))
$(eval $(call suite,fftv_sdf,fftv_sdf,$(FFTV),test_fftv_sdf))
$(eval $(call suite,fftv_cmul3,fftv_sdf,$(FFTV),test_fftv_sdf,-GCMUL3=1 -GBRAM_MIN=128))
$(eval $(call suite,fftv_exact,fftv_sdf,$(FFTV),test_fftv_exact))
$(eval $(call suite,fftv_exact_cmul3,fftv_sdf,$(FFTV),test_fftv_exact,-GCMUL3=1 -GBRAM_MIN=128))
$(eval $(call suite,fftv_switch,fftv_sdf,$(FFTV),test_fftv_switch,-GCMUL3=1 -GBRAM_MIN=128))
$(eval $(call suite,fft_switch_ctrl,fft_switch_ctrl,$(RTL)/fft_switch_ctrl.v,test_fft_switch_ctrl))
$(eval $(call suite,fft_engine,fft_engine,$(ENG),test_fft_engine,-GPIPES=1 -GBACKOFF=0,test_switch_warmup_and_stream))
$(eval $(call suite,fft_engine_pipes,fft_engine,$(ENG),test_fft_engine,-GPIPES=2 -GBACKOFF=0,test_pipe_count))
$(eval $(call suite,fft_engine_backoff,fft_engine,$(ENG),test_fft_engine,-GPIPES=1 -GBACKOFF=1,test_backoff))

.PHONY: venv test lint test_twiddle_rom
venv:
	$(PYTHON) -m venv $(VENV)
	$(VENV)/bin/pip install -r test/requirements.txt

test_twiddle_rom:
	$(PYTHON_BIN) test/gen_twiddle_rom.py --verify

test: test_twiddle_rom $(SUITES)

lint:
	verilator --lint-only --Wall -Wno-DECLFILENAME -Wno-UNUSED -Wno-MULTITOP \
		-Wno-ASCRANGE $(RTL)/*.v

ifneq ($(wildcard $(COCOTB_CONFIG)),)
include $(shell $(COCOTB_CONFIG) --makefiles)/Makefile.sim
endif

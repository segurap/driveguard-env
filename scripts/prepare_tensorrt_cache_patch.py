"""Generate an opt-in cache-first patch from the retained installed-source export."""

import difflib
import hashlib
import json
from pathlib import Path


def replace_once(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f'Expected one inspected source block: {old[:70]}')
    return text.replace(old, new, 1)


def main():
    root = Path(__file__).resolve().parents[1]
    exported = (root / 'artifacts/phase1/tensorrt-cache-source.txt').read_text(encoding='utf-8-sig')
    relative = 'perception/autoware_tensorrt_common/src/tensorrt_common.cpp'
    marker = f'SOURCE /home/dev/autoware/src/universe/autoware_universe/{relative}\n'
    original = exported.split(marker, 1)[1].split('\nSOURCE ', 1)[0]
    source = replace_once(original, '#include <cmath>\n', '#include <cmath>\n#include <cstdlib>\n')
    source = replace_once(source, '  if (!initialize()) {\n', '''  // Experimental, opt-in FP16 cache path. Public object layout is unchanged.
  const auto cache_first = std::getenv("DRIVEGUARD_TRT_CACHE_FIRST");
  if (
    cache_first && std::string(cache_first) == "1" && trt_config_->precision == "fp16" &&
    !trt_config_->profile_per_layer && trt_config_->dla_core_id == -1 &&
    fs::exists(trt_config_->onnx_path) && trt_config_->onnx_path.extension() == ".onnx" &&
    fs::exists(trt_config_->engine_path) && validateEngine() && loadEngine()) {
    logger_->log(nvinfer1::ILogger::Severity::kINFO, "DriveGuard: cached engine, builder deferred");
    return;
  }
  if (!initialize()) {
''')
    source = replace_once(source, '  // Set input profile\n', '''  if (!builder_ && engine_) {
    // Index-based callers need names resolved before the existing profile checks.
    std::vector<std::size_t> unnamed_profiles;
    if (profile_dims_) {
      for (std::size_t i = 0; i < profile_dims_->size(); ++i) {
        auto & dim = profile_dims_->at(i);
        if (dim.tensor_name.empty()) {
          unnamed_profiles.push_back(i);
          const auto name = getIOTensorName(dim.tensor_index);
          if (name) dim.tensor_name = name;
        }
      }
    }
    if (validateNetworkIO() && validateProfileDims()) {
      logger_->log(nvinfer1::ILogger::Severity::kINFO, "DriveGuard: cached engine validated without builder");
      return true;
    }
    for (const auto i : unnamed_profiles) profile_dims_->at(i).tensor_name.clear();
    context_.reset();
    engine_.reset();
    if (!initialize()) return false;
  }

  // Set input profile
''')
    for method in ('getBuilderConfig', 'getNetwork'):
        signature = ('std::shared_ptr<nvinfer1::IBuilderConfig>' if method == 'getBuilderConfig'
                     else 'std::shared_ptr<nvinfer1::INetworkDefinition>')
        block = f'{signature} TrtCommon::{method}()\n{{\n'
        source = replace_once(source, block, block + '''  if (!builder_) {
    // Callers that edit/inspect the parsed network retain eager-build semantics.
    if (!initialize()) throw std::runtime_error("Failed to initialize TensorRT builder");
  }
''')
    for method in ('getInputDims', 'getOutputDims'):
        block = f'nvinfer1::Dims TrtCommon::{method}(const int32_t index) const\n{{\n'
        source = replace_once(source, block, block + '''  if (!network_) {
    // Preserve ONNX dimension semantics for legacy const inspection calls.
    (void)const_cast<TrtCommon *>(this)->getNetwork();
  }
''')
    source = replace_once(source, '  auto const blob = reinterpret_cast<uint8_t *>(engine_str.data());\n', '''  if (engine_str.size() <= TRT_PATCH_IDX) {
    logger_->log(nvinfer1::ILogger::Severity::kWARNING, "Engine header is truncated");
    return false;
  }
  auto const blob = reinterpret_cast<uint8_t *>(engine_str.data());
''')
    patch = ''.join(difflib.unified_diff(original.splitlines(keepends=True), source.splitlines(keepends=True),
                                         fromfile=f'a/{relative}', tofile=f'b/{relative}'))
    target = root / 'patches/universe/autoware_universe/0002-tensorrt-cache-first.patch'
    target.write_text(patch, encoding='utf-8', newline='\n')
    data = original.encode()
    manifest = {'source_blob': hashlib.sha1(b'blob ' + str(len(data)).encode() + b'\0' + data).hexdigest(),
                'source_sha256': hashlib.sha256(data).hexdigest(), 'source_relative': relative,
                'patch_sha256': hashlib.sha256(patch.encode()).hexdigest(), 'default_enabled': False}
    (root / 'artifacts/phase1/tensorrt-cache-patch.json').write_text(json.dumps(manifest, indent=2))
    print(json.dumps(manifest, indent=2))


if __name__ == '__main__':
    main()

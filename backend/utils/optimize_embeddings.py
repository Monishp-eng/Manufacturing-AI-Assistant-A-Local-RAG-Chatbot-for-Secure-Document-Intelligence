"""Utility to export and quantize BAAI/bge-small-en-v1.5 model to ONNX locally and offline."""

import os
from pathlib import Path
import torch
from transformers import AutoModel, AutoTokenizer

def export_and_quantize():
    model_name = "BAAI/bge-small-en-v1.5"
    backend_dir = Path(__file__).resolve().parent.parent
    output_dir = backend_dir / "data" / "models"
    output_dir.mkdir(parents=True, exist_ok=True)
    
    onnx_path = output_dir / "bge_small.onnx"
    quantized_path = output_dir / "bge_small_quantized.onnx"
    
    print(f"Loading local cached PyTorch model for {model_name}...")
    tokenizer = AutoTokenizer.from_pretrained(model_name)
    model = AutoModel.from_pretrained(model_name)
    model.eval()
    
    # 1. Export PyTorch model to ONNX format
    print(f"Exporting model to ONNX format at {onnx_path}...")
    dummy_text = ["This is a simple test sentence for checking ONNX export shapes."]
    inputs = tokenizer(dummy_text, padding=True, truncation=True, max_length=512, return_tensors="pt")
    
    # BERT expects input_ids, attention_mask, and token_type_ids
    input_names = ["input_ids", "attention_mask", "token_type_ids"]
    output_names = ["last_hidden_state"]
    
    dynamic_axes = {
        "input_ids": {0: "batch_size", 1: "sequence_length"},
        "attention_mask": {0: "batch_size", 1: "sequence_length"},
        "token_type_ids": {0: "batch_size", 1: "sequence_length"},
        "last_hidden_state": {0: "batch_size", 1: "sequence_length"},
    }
    
    with torch.no_grad():
        torch.onnx.export(
            model,
            args=(
                inputs["input_ids"],
                inputs["attention_mask"],
                inputs["token_type_ids"]
            ),
            f=str(onnx_path),
            input_names=input_names,
            output_names=output_names,
            dynamic_axes=dynamic_axes,
            opset_version=14,
            do_constant_folding=True
        )
    
    print("ONNX model successfully exported.")
    
    # 2. Dynamic Quantization to INT8
    print("Starting INT8 dynamic quantization...")
    from onnxruntime.quantization import quantize_dynamic, QuantType
    
    quantize_dynamic(
        model_input=str(onnx_path),
        model_output=str(quantized_path),
        weight_type=QuantType.QInt8
    )
    
    print(f"Quantized model successfully written to {quantized_path}")
    
    # Clean up the large raw unquantized model to save space
    if onnx_path.exists():
        try:
            onnx_path.unlink()
            print("Cleaned up unquantized raw ONNX file.")
        except Exception as e:
            print(f"Failed to delete unquantized raw ONNX file: {e}")
            
    print("Optimization process completed successfully!")

if __name__ == "__main__":
    export_and_quantize()

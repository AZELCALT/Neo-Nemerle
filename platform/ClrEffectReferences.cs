using System;
using System.Collections.Generic;
using System.Linq;
using Mono.Cecil;
using Mono.Cecil.Cil;

namespace Nemerle.Platform
{
    public sealed partial class ClrEmission
    {
        private readonly HashSet<string> effectAddressMethods = new HashSet<string>(StringComparer.Ordinal);

        // Only compiler-created location getters enter this list. Source ref
        // capture checks still run before their ordinary closure conversion.
        public void EffectReferenceAddress(string owner, string method)
        {
            lock (effectAddressMethods) effectAddressMethods.Add(owner.Replace('+', '/') + "::" + method);
        }

        private void PatchEffectReferences(ModuleDefinition module)
        {
            var changed = new HashSet<string>(StringComparer.Ordinal);
            foreach (var type in AllTypes(module.Types))
            {
                foreach (var method in type.Methods)
                {
                    bool getter = effectAddressMethods.Contains(type.FullName + "::" + method.Name);
                    bool runtimeDelegate = module.Assembly.Name.Name == "Nemerle" &&
                        type.FullName == "Nemerle.effect_runtime/EffectStorageAddress`1" &&
                        (method.Name == "Invoke" || method.Name == "EndInvoke");
                    bool runtimeAddress = module.Assembly.Name.Name == "Nemerle" &&
                        type.FullName == "Nemerle.effect_runtime/EffectReference`1" && method.Name == "Address";
                    if (!getter && !runtimeDelegate && !runtimeAddress) continue;
                    if (method.ReturnType is ByReferenceType) continue;
                    if (getter)
                    {
                        // The getter contains only a compiler-selected storage
                        // recipe. Never turn a frame-local value into an address.
                        var returns = method.Body.Instructions.Where(i => i.OpCode == OpCodes.Ret).ToArray();
                        if (returns.Length != 1) throw new InvalidOperationException("Invalid effect reference getter control flow.");
                        var load = returns[0].Previous;
                        while (load != null && load.OpCode == OpCodes.Nop) load = load.Previous;
                        if (load == null) throw new InvalidOperationException("Missing effect reference getter storage.");
                        if (load.OpCode == OpCodes.Ldobj && load.Previous != null &&
                            load.Previous.Operand is MethodReference &&
                            ((MethodReference)load.Previous.Operand).ReturnType is ByReferenceType)
                        { var previous = load.Previous; method.Body.GetILProcessor().Remove(load); load = previous; }
                        if (load.Previous != null && load.Previous.OpCode == OpCodes.Volatile)
                            method.Body.GetILProcessor().Remove(load.Previous);
                        if (load.OpCode == OpCodes.Ldfld) load.OpCode = OpCodes.Ldflda;
                        else if (load.OpCode == OpCodes.Ldsfld) load.OpCode = OpCodes.Ldsflda;
                        else if (load.OpCode.Code == Code.Ldelem_Any || load.OpCode.Code == Code.Ldelem_I4 ||
                                 load.OpCode.Code == Code.Ldelem_Ref || load.OpCode.Code == Code.Ldelem_I8 ||
                                 load.OpCode.Code == Code.Ldelem_R4 || load.OpCode.Code == Code.Ldelem_R8 ||
                                 load.OpCode.Code == Code.Ldelem_I1 || load.OpCode.Code == Code.Ldelem_U1 ||
                                 load.OpCode.Code == Code.Ldelem_I2 || load.OpCode.Code == Code.Ldelem_U2 ||
                                 load.OpCode.Code == Code.Ldelem_U4 || load.OpCode.Code == Code.Ldelem_I)
                        { load.OpCode = OpCodes.Ldelema; load.Operand = method.ReturnType; }
                        else if (load.Operand is MethodReference &&
                                 ((MethodReference)load.Operand).Name.StartsWith("_N_ownership_storage_get_", StringComparison.Ordinal))
                        {
                            var source = (MethodReference)load.Operand;
                            var reference = new MethodReference(source.Name.Replace("_N_ownership_storage_get_", "_N_ownership_storage_ref_"),
                                new ByReferenceType(source.ReturnType), source.DeclaringType) { HasThis = source.HasThis };
                            foreach (var parameter in source.Parameters) reference.Parameters.Add(new ParameterDefinition(parameter.ParameterType));
                            load.Operand = reference;
                        }
                        else if (load.Operand is MethodReference &&
                                 ((MethodReference)load.Operand).DeclaringType is ArrayType &&
                                 ((MethodReference)load.Operand).Name == "Get")
                        {
                            var source = (MethodReference)load.Operand;
                            var reference = new MethodReference("Address", new ByReferenceType(source.ReturnType), source.DeclaringType) { HasThis = true };
                            foreach (var parameter in source.Parameters) reference.Parameters.Add(new ParameterDefinition(parameter.ParameterType));
                            load.Operand = reference;
                        }
                        else if (load.OpCode != OpCodes.Ldflda && load.OpCode != OpCodes.Ldsflda && load.OpCode != OpCodes.Ldelema &&
                                 !(load.Operand is MethodReference && ((MethodReference)load.Operand).ReturnType is ByReferenceType))
                            throw new InvalidOperationException("An effect reference getter must return stable field or array storage.");
                    }
                    if (runtimeAddress)
                    {
                        var field = type.Fields.Single(f => f.Name == "address");
                        method.Body = new MethodBody(method);
                        var il = method.Body.GetILProcessor();
                        var invoke = new MethodReference("Invoke", new ByReferenceType(method.ReturnType), field.FieldType)
                            { HasThis = true };
                        il.Emit(OpCodes.Ldarg_0);
                        il.Emit(OpCodes.Ldfld, field);
                        il.Emit(OpCodes.Callvirt, invoke);
                        il.Emit(OpCodes.Ret);
                        method.DebugInformation.SequencePoints.Clear();
                        method.DebugInformation.Scope = null;
                    }
                    changed.Add(type.FullName + "::" + method.Name);
                    method.ReturnType = new ByReferenceType(method.ReturnType);
                }
            }
            // Calls saved before the backend signature change must name the
            // same managed-reference return. No native pointer is stored.
            foreach (var type in AllTypes(module.Types))
                foreach (var method in type.Methods.Where(m => m.HasBody))
                    foreach (var instruction in method.Body.Instructions)
                    {
                        var target = instruction.Operand as MethodReference;
                        if (target != null && !(target.ReturnType is ByReferenceType) &&
                            changed.Contains(target.DeclaringType.GetElementType().FullName + "::" + target.Name))
                            target.ReturnType = new ByReferenceType(target.ReturnType);
                    }
        }
    }
}

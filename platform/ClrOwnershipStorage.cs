using System;
using System.Collections.Generic;
using System.Linq;
using System.Runtime.CompilerServices;
using Mono.Cecil;
using Mono.Cecil.Cil;

namespace Nemerle.Platform
{
    public sealed partial class ClrEmission
    {
        private sealed class OwnershipStorage
        {
            internal string Assembly;
            internal string Type;
            internal string Field;
            internal bool ValueType;
        }

        private readonly List<OwnershipStorage> ownershipStorage = new List<OwnershipStorage>();

        // Only checked ownership projections register these slots. The compiler
        // continues to enforce ordinary source visibility before this backend pass.
        public void OwnershipStorageField(string assembly, string type, string field, bool valueType)
        {
            type = type.Replace('+', '/');
            lock (ownershipStorage)
                if (!ownershipStorage.Any(s => s.Assembly == assembly && s.Type == type && s.Field == field))
                    ownershipStorage.Add(new OwnershipStorage { Assembly = assembly, Type = type,
                        Field = field, ValueType = valueType });
        }

        public static string OwnershipStorageName(string operation, string field)
        {
            return "_N_ownership_storage_" + operation + "_" + field;
        }

        private static TypeReference OwnershipReceiver(TypeReference owner, bool valueType)
        {
            return valueType ? new ByReferenceType(owner) : owner;
        }

        private static TypeReference OwnershipSelf(TypeDefinition owner)
        {
            if (!owner.HasGenericParameters) return owner;
            var self = new GenericInstanceType(owner);
            foreach (var argument in owner.GenericParameters) self.GenericArguments.Add(argument);
            return self;
        }

        private static TypeReference OwnershipSignatureReceiver(TypeReference owner)
        {
            var instance = owner as GenericInstanceType;
            if (instance == null) return owner;
            var definition = instance.ElementType;
            while (definition.GenericParameters.Count < instance.GenericArguments.Count)
                definition.GenericParameters.Add(new GenericParameter("T" + definition.GenericParameters.Count, definition));
            var self = new GenericInstanceType(definition);
            foreach (var parameter in definition.GenericParameters) self.GenericArguments.Add(parameter);
            return self;
        }

        private static void MarkOwnershipStorage(ModuleDefinition module, TypeDefinition owner, MethodDefinition method)
        {
            method.CustomAttributes.Add(new CustomAttribute(module.ImportReference(
                typeof(CompilerGeneratedAttribute).GetConstructor(Type.EmptyTypes))));
            // Policy-bearing types already carry the target's supported feature
            // marker. Keep generated storage entries behind that same CLR boundary.
            var feature = owner.CustomAttributes.FirstOrDefault(a => a.AttributeType.FullName ==
                "System.Runtime.CompilerServices.CompilerFeatureRequiredAttribute" && a.ConstructorArguments.Count == 1 &&
                (string)a.ConstructorArguments[0].Value == "NemerleOwnership");
            if (feature != null)
            {
                var marker = new CustomAttribute(module.ImportReference(feature.Constructor));
                marker.ConstructorArguments.Add(new CustomAttributeArgument(module.TypeSystem.String, "NemerleOwnership"));
                method.CustomAttributes.Add(marker);
            }
        }

        private static bool IsOwnershipStorage(MethodDefinition method, TypeReference receiver, FieldDefinition field, string operation)
        {
            if (!method.IsPublic || !method.IsStatic || !method.HasBody ||
                !method.CustomAttributes.Any(a => a.AttributeType.FullName == typeof(CompilerGeneratedAttribute).FullName)) return false;
            var result = operation == "set" ? "System.Void" : operation == "ref" ? field.FieldType.FullName + "&" : field.FieldType.FullName;
            if (method.ReturnType.FullName != result || method.Parameters.Count != (operation == "set" ? 2 : 1) ||
                method.Parameters[0].ParameterType.FullName != receiver.FullName ||
                operation == "set" && method.Parameters[1].ParameterType.FullName != field.FieldType.FullName) return false;
            var body = method.Body.Instructions;
            var isVolatile = operation != "ref" && OwnershipVolatile(field.FieldType);
            if (body.Count != (operation == "set" ? 4 : 3) + (isVolatile ? 1 : 0) || body[0].OpCode != OpCodes.Ldarg_0 ||
                body[body.Count - 1].OpCode != OpCodes.Ret || operation == "set" && body[1].OpCode != OpCodes.Ldarg_1) return false;
            if (isVolatile && body[body.Count - 3].OpCode != OpCodes.Volatile) return false;
            var access = body[body.Count - 2];
            var slot = access.Operand as FieldReference;
            return access.OpCode == (operation == "set" ? OpCodes.Stfld : operation == "ref" ? OpCodes.Ldflda : OpCodes.Ldfld) &&
                slot != null && slot.Name == field.Name && slot.DeclaringType.GetElementType().FullName == field.DeclaringType.FullName;
        }

        private static bool OwnershipVolatile(TypeReference type)
        {
            while (type is RequiredModifierType || type is OptionalModifierType)
            {
                var required = type as RequiredModifierType;
                if (required != null && required.ModifierType.FullName == "System.Runtime.CompilerServices.IsVolatile") return true;
                type = ((TypeSpecification)type).ElementType;
            }
            return false;
        }

        private void DefineOwnershipStorage(ModuleDefinition module, TypeDefinition owner, FieldDefinition field)
        {
            if (field.IsStatic || !field.IsPrivate || field.IsInitOnly || field.IsLiteral)
                throw new InvalidOperationException("An exclusive ownership slot must be a mutable private instance field: " + field.FullName);
            var self = OwnershipSelf(owner);
            var slot = new FieldReference(field.Name, field.FieldType, self);
            foreach (var operation in new[] { "get", "set", "ref" })
            {
                var name = OwnershipStorageName(operation, field.Name);
                var existing = owner.Methods.Where(m => m.Name == name).ToArray();
                var receiver = OwnershipReceiver(self, owner.IsValueType);
                if (Reusing && existing.Length == 1 && IsOwnershipStorage(existing[0], receiver, field, operation)) continue;
                if (existing.Length != 0)
                    throw new InvalidOperationException("Generated ownership storage entry collides with an existing member: " + name);
                var result = operation == "set" ? module.TypeSystem.Void :
                    operation == "ref" ? new ByReferenceType(field.FieldType) : field.FieldType;
                var method = new MethodDefinition(name,
                    MethodAttributes.Public | MethodAttributes.Static | MethodAttributes.HideBySig, result);
                method.Parameters.Add(new ParameterDefinition("owner", ParameterAttributes.None,
                    receiver));
                if (operation == "set")
                    method.Parameters.Add(new ParameterDefinition("value", ParameterAttributes.None, field.FieldType));
                var il = method.Body.GetILProcessor();
                il.Emit(OpCodes.Ldarg_0);
                if (operation == "set") il.Emit(OpCodes.Ldarg_1);
                // Taking an address does not load or store the value. The CLR
                // rejects volatile.ldflda; the native ref consumer supplies the
                // memory semantics of its own operation (e.g. Interlocked).
                if (operation != "ref" && OwnershipVolatile(field.FieldType)) il.Emit(OpCodes.Volatile);
                il.Emit(operation == "set" ? OpCodes.Stfld : operation == "ref" ? OpCodes.Ldflda : OpCodes.Ldfld, slot);
                il.Emit(OpCodes.Ret);
                MarkOwnershipStorage(module, owner, method);
                owner.Methods.Add(method);
            }
        }

        private static string OwnershipScope(ModuleDefinition module, TypeReference owner)
        {
            var scope = owner.GetElementType().Scope;
            var assembly = scope as AssemblyNameReference;
            return assembly != null ? assembly.FullName : module.Assembly.Name.FullName;
        }

        private void PatchOwnershipStorage(ModuleDefinition module)
        {
            foreach (var state in ownershipStorage)
            {
                var assembly = state.Assembly ?? module.Assembly.Name.FullName;
                TypeDefinition local = null;
                if (assembly == module.Assembly.Name.FullName)
                {
                    local = FindType(module.Types, state.Type);
                    if (local == null) throw new InvalidOperationException("Missing ownership storage type: " + state.Type);
                    var field = local.Fields.Single(f => f.Name == state.Field);
                    DefineOwnershipStorage(module, local, field);
                }
                foreach (var type in AllTypes(module.Types))
                {
                    if (local != null && Within(type, local)) continue;
                    foreach (var method in type.Methods)
                    {
                        if (!method.HasBody) continue;
                        foreach (var instruction in method.Body.Instructions)
                        {
                            var field = instruction.Operand as FieldReference;
                            if (field == null || field.Name != state.Field ||
                                field.DeclaringType.GetElementType().FullName != state.Type ||
                                OwnershipScope(module, field.DeclaringType) != assembly) continue;
                            string operation;
                            if (instruction.OpCode == OpCodes.Ldfld) operation = "get";
                            else if (instruction.OpCode == OpCodes.Stfld) operation = "set";
                            else if (instruction.OpCode == OpCodes.Ldflda) operation = "ref";
                            else continue;
                            var result = operation == "set" ? module.TypeSystem.Void :
                                operation == "ref" ? new ByReferenceType(field.FieldType) : field.FieldType;
                            var entry = new MethodReference(OwnershipStorageName(operation, field.Name), result, field.DeclaringType);
                            entry.Parameters.Add(new ParameterDefinition(OwnershipReceiver(
                                OwnershipSignatureReceiver(field.DeclaringType), state.ValueType)));
                            if (operation == "set") entry.Parameters.Add(new ParameterDefinition(field.FieldType));
                            instruction.OpCode = OpCodes.Call;
                            instruction.Operand = entry;
                            // Keep labels and sequence points on the prefix, but
                            // perform its barrier inside the accessor. A volatile
                            // prefix is not a valid prefix of a method call.
                            if (instruction.Previous != null && instruction.Previous.OpCode == OpCodes.Volatile)
                                instruction.Previous.OpCode = OpCodes.Nop;
                        }
                    }
                }
            }
        }
    }
}
